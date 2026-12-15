//! Parallel repository file walker, SHA-256 hasher, LOC counter, and fast identifier pre-scanner.

use rayon::prelude::*;
use sha2::{Digest, Sha256};
use std::collections::{HashSet, BTreeSet};
use std::fs;
use std::path::{Path, PathBuf};
use walkdir::WalkDir;

pub fn lang_by_ext(ext_lower: &str) -> &'static str {
    match ext_lower {
        ".py" => "python",
        ".java" => "java",
        ".kt" | ".kts" => "kotlin",
        ".sh" => "shell",
        ".smali" => "smali",
        ".js" | ".jsx" | ".mjs" | ".cjs" => "javascript",
        ".ts" | ".tsx" | ".mts" | ".cts" => "typescript",
        ".go" => "go",
        ".rs" => "rust",
        ".c" | ".h" => "c",
        ".cpp" => "cpp",
        ".md" => "markdown",
        ".json" => "json",
        ".yml" | ".yaml" => "yaml",
        ".xml" => "xml",
        ".toml" => "toml",
        ".tsv" => "tsv",
        ".txt" => "text",
        _ => "other",
    }
}

pub fn is_parsed_lang(lang: &str) -> bool {
    matches!(lang, "python" | "java" | "javascript" | "typescript")
}

pub fn count_loc(bytes: &[u8]) -> usize {
    if bytes.is_empty() {
        return 0;
    }
    let newlines = bytes.iter().filter(|&&b| b == b'\n').count();
    if bytes.last() == Some(&b'\n') {
        newlines
    } else {
        newlines + 1
    }
}

pub fn sha256_hex(bytes: &[u8]) -> String {
    let digest = Sha256::digest(bytes);
    let mut hex = String::with_capacity(64);
    const HEX: &[u8; 16] = b"0123456789abcdef";
    for &b in digest.as_slice() {
        hex.push(HEX[(b >> 4) as usize] as char);
        hex.push(HEX[(b & 0x0f) as usize] as char);
    }
    hex
}

#[derive(Debug, Clone)]
pub struct ScannedFile {
    pub rel_path: String,
    pub lang: String,
    pub loc: usize,
    pub sha256: String,
    pub content: Option<Vec<u8>>,
}

/// Walk `root` skipping `skip_dirs`, `*.egg-info`, and symlinks, then read/hash files in parallel.
/// If `include_parsed_bytes` is true, raw file bytes are returned for parsed languages (<= 16 MiB).
pub fn walk_and_hash(
    root: &Path,
    skip_dirs: &HashSet<String>,
    include_parsed_bytes: bool,
) -> Result<Vec<ScannedFile>, String> {
    if !root.is_dir() {
        return Err(format!("not a directory: {}", root.display()));
    }

    let mut entries: Vec<(String, PathBuf, &'static str)> = Vec::new();
    let walker = WalkDir::new(root)
        .follow_links(false)
        .into_iter()
        .filter_entry(|entry| {
            if entry.depth() == 0 {
                return true;
            }
            if entry.file_type().is_symlink() {
                return false;
            }
            if entry.file_type().is_dir() {
                let name = entry.file_name().to_string_lossy();
                if skip_dirs.contains(name.as_ref()) || name.ends_with(".egg-info") {
                    return false;
                }
            }
            true
        });

    for entry in walker.flatten() {
        if entry.depth() == 0 || !entry.file_type().is_file() || entry.file_type().is_symlink() {
            continue;
        }
        let full = entry.path().to_path_buf();
        let rel = match full.strip_prefix(root) {
            Ok(r) => r.to_string_lossy().replace('\\', "/"),
            Err(_) => continue,
        };
        let ext = entry
            .path()
            .extension()
            .map(|e| format!(".{}", e.to_string_lossy().to_ascii_lowercase()))
            .unwrap_or_default();
        let lang = lang_by_ext(&ext);
        entries.push((rel, full, lang));
    }

    const MAX_INLINE_BYTES: usize = 16 * 1024 * 1024;
    let mut results: Vec<ScannedFile> = entries
        .into_par_iter()
        .filter_map(|(rel_path, full, lang)| {
            let bytes = fs::read(&full).ok()?;
            let loc = count_loc(&bytes);
            let sha256 = sha256_hex(&bytes);
            let content = if include_parsed_bytes && is_parsed_lang(lang) && bytes.len() <= MAX_INLINE_BYTES {
                Some(bytes)
            } else {
                None
            };
            Some(ScannedFile {
                rel_path,
                lang: lang.to_string(),
                loc,
                sha256,
                content,
            })
        })
        .collect();

    results.sort_by(|a, b| a.rel_path.cmp(&b.rel_path));
    Ok(results)
}

/// Parallel SHA-256 hashing of a specific list of repo-relative paths.
pub fn hash_files(root: &Path, rel_paths: &[String]) -> Vec<(String, Option<String>)> {
    rel_paths
        .par_iter()
        .map(|rel| {
            let full = root.join(rel);
            let digest = fs::read(&full).ok().map(|b| sha256_hex(&b));
            (rel.clone(), digest)
        })
        .collect()
}

/// Fast byte-level LOC counter + unique ASCII identifier pre-scanner.
pub fn prescan_identifiers(src: &[u8]) -> (usize, Vec<String>) {
    let loc = count_loc(src);
    let mut idents: BTreeSet<String> = BTreeSet::new();
    let mut i = 0;
    let n = src.len();
    while i < n {
        let b = src[i];
        if b.is_ascii_alphabetic() || b == b'_' || b == b'$' {
            let start = i;
            i += 1;
            while i < n && (src[i].is_ascii_alphanumeric() || src[i] == b'_' || src[i] == b'$') {
                i += 1;
            }
            if i - start >= 2 && i - start <= 128 {
                if let Ok(s) = std::str::from_utf8(&src[start..i]) {
                    idents.insert(s.to_string());
                }
            }
        } else {
            i += 1;
        }
    }
    (loc, idents.into_iter().collect())
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::{SystemTime, UNIX_EPOCH};

    fn make_temp_dir(label: &str) -> PathBuf {
        let nanos = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let dir = std::env::temp_dir().join(format!("cg_fast_{label}_{nanos}"));
        fs::create_dir_all(&dir).unwrap();
        dir
    }

    #[test]
    fn test_count_loc_and_sha256() {
        assert_eq!(count_loc(b""), 0);
        assert_eq!(count_loc(b"one"), 1);
        assert_eq!(count_loc(b"one\n"), 1);
        assert_eq!(count_loc(b"one\ntwo"), 2);
        assert_eq!(count_loc(b"one\ntwo\n"), 2);
        assert_eq!(
            sha256_hex(b""),
            "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
        );
    }

    #[test]
    fn test_walk_and_hash_skips_dirs_and_symlinks() {
        let root = make_temp_dir("walk");
        fs::create_dir_all(root.join("pkg")).unwrap();
        fs::create_dir_all(root.join("node_modules")).unwrap();
        fs::create_dir_all(root.join("foo.egg-info")).unwrap();
        fs::write(root.join("app.py"), b"def main():\n    return 1\n").unwrap();
        fs::write(root.join("pkg/util.ts"), b"export const x = 1;").unwrap();
        fs::write(root.join("node_modules/skip.js"), b"ignored").unwrap();
        fs::write(root.join("foo.egg-info/PKG-INFO"), b"ignored").unwrap();
        #[cfg(unix)]
        {
            let _ = std::os::unix::fs::symlink(root.join("app.py"), root.join("link.py"));
        }

        let skip: HashSet<String> = ["node_modules".to_string()].into_iter().collect();
        let scanned = walk_and_hash(&root, &skip, true).unwrap();
        let rels: Vec<&str> = scanned.iter().map(|f| f.rel_path.as_str()).collect();
        assert_eq!(rels, vec!["app.py", "pkg/util.ts"]);
        assert_eq!(scanned[0].lang, "python");
        assert_eq!(scanned[0].loc, 2);
        assert!(scanned[0].content.is_some());
        assert_eq!(scanned[1].lang, "typescript");
        assert_eq!(scanned[1].loc, 1);

        let hashed = hash_files(&root, &["app.py".to_string(), "missing.py".to_string()]);
        assert_eq!(hashed[0].1.as_deref(), Some(scanned[0].sha256.as_str()));
        assert!(hashed[1].1.is_none());

        let _ = fs::remove_dir_all(&root);
    }

    #[test]
    fn test_prescan_identifiers() {
        let (loc, idents) = prescan_identifiers(b"def compute_total(a, b):\n    return a + b\n");
        assert_eq!(loc, 2);
        assert!(idents.contains(&"compute_total".to_string()));
        assert!(idents.contains(&"return".to_string()));
        assert!(!idents.contains(&"a".to_string()));
    }
}
