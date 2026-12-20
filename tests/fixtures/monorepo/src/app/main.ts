import { make } from "@app/util";
import { make as again } from "src/app/util";
import { tag } from "@demo/shared";
import { help, query } from "@demo/shared/helpers";
import { run } from "@demo/cli";

export function main(): number {
  return make() + again() + tag.length + help() + query() + run();
}
