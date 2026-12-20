import { load } from "@api/db";

export function serve(): number {
  return load();
}
