#!/usr/bin/env python3
"""Reproducible Scala -> .NET inventory for the FPP compiler (Jira SCN-2).

Every number written by this script comes from a tool run against the checkout:
  * sbt (projects, projectDependencies, libraryDependencies, dependencyList, dependencyTree)
  * cloc (LOC over `git ls-files`, i.e. tracked files only)
  * git log / git blame (owners)
  * scalameta, via ConstructCounter.scala run with scala-cli (constructs and imports)

Usage (from anywhere):
  python3 docs/migration/scripts/inventory.py

Environment:
  SBT             sbt launcher (default: sbt)
  SBT_EXTRA_ARGS  extra sbt flags, e.g. a repository mirror
  SCALA_CLI       scala-cli launcher (default: scala-cli)
"""

import atexit
import csv
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
OUT_DIR = SCRIPT_DIR.parent
RAW_DIR = OUT_DIR / "raw"
# sbt captures go here first and are copied to RAW_DIR only after every output is generated.
STAGE_DIR = Path(tempfile.mkdtemp(prefix="inventory-raw-"))
atexit.register(shutil.rmtree, STAGE_DIR, ignore_errors=True)
REPO = SCRIPT_DIR.parents[2]
COMPILER = REPO / "compiler"
DOC = OUT_DIR / "scala-to-dotnet-inventory.md"

SBT = os.environ.get("SBT", "sbt")
SBT_EXTRA = shlex.split(os.environ.get("SBT_EXTRA_ARGS", ""))
SCALA_CLI = os.environ.get("SCALA_CLI", "scala-cli")
SBT_PROJECTS = ("root", "lib", "fpp")

# sbt sub-projects defined in compiler/build.sbt, plus repo areas that are not
# sbt projects but would still have to move (reported for completeness).
MODULES = [
    {"module": "root", "sbt_project": "root", "base_dir": "compiler",
     "paths": ["compiler/build.sbt", "compiler/project"], "main": [], "test": [],
     "blame": ["compiler/build.sbt", "compiler/project"]},
    {"module": "lib", "sbt_project": "lib", "base_dir": "compiler/lib",
     "paths": ["compiler/lib"], "main": ["compiler/lib/src/main"],
     "test": ["compiler/lib/src/test", "compiler/lib/test"], "blame": None},
    {"module": "fpp", "sbt_project": "fpp", "base_dir": "compiler/tools/fpp",
     "paths": ["compiler/tools/fpp"], "main": ["compiler/tools/fpp/src/main"],
     "test": [], "blame": None,
     # Each CLI lived in compiler/tools/fpp-<tool>/{src,build.sbt} before it moved into compiler/tools/fpp.
     "history_paths": ["compiler/tools/fpp", ":(glob)compiler/tools/fpp-*/src/**", ":(glob)compiler/tools/fpp-*/build.sbt"]},
    {"module": "fpp-tool-test-harnesses", "sbt_project": "", "base_dir": "compiler/tools/fpp-*",
     "paths": ["compiler/tools"], "exclude": ["compiler/tools/fpp/"], "main": [], "test": [],
     "blame": None, "history_exclude": [r"compiler/tools/fpp/", r"compiler/tools/fpp-[^/]+/src/", r"compiler/tools/fpp-[^/]+/build\.sbt$"]},
    {"module": "python-launcher", "sbt_project": "", "base_dir": "python",
     "paths": ["python"], "main": [], "test": [], "blame": None},
]

# .NET 8 mapping for every artifact reported by sbt dependencyList.
# fit: direct = drop-in concept; partial = equivalent exists but semantics differ;
# no equivalent = nothing comparable in the BCL or mainstream NuGet.
DOTNET = {
    "scopt": ("System.CommandLine (NuGet)", "direct",
              "OParser builder DSL -> RootCommand/Option<T>; 13 tool entry points to port."),
    "circe-core": ("System.Text.Json", "partial",
                   "Encoder/Decoder type classes -> JsonConverter<T>; Json AST -> JsonNode."),
    "circe-generic": ("System.Text.Json source generator + [JsonPolymorphic]/[JsonDerivedType]", "partial",
                      "Compile-time derivation for sealed ADTs. Circe wraps each variant as {\"Variant\": {...}} (see fpp-to-json "
                      "fixtures); [JsonPolymorphic] uses a discriminator property instead, so keeping the JSON shape needs "
                      "hand-written converters per hierarchy."),
    "circe-parser": ("System.Text.Json (JsonDocument / JsonNode.Parse)", "direct", ""),
    "circe-jawn": ("System.Text.Json (Utf8JsonReader)", "direct", "Transitive (circe-parser backend); no direct use."),
    "circe-numbers": ("System.Decimal / System.Numerics.BigInteger", "direct", "Transitive; no direct use."),
    "jawn-parser": ("System.Text.Json (Utf8JsonReader)", "direct", "Transitive; no direct use."),
    "cats-core": ("no equivalent (LanguageExt.Core is the nearest third-party option)", "no equivalent",
                  "Transitive via circe only; not imported by FPP code."),
    "cats-kernel": ("no equivalent (LanguageExt.Core is the nearest third-party option)", "no equivalent",
                    "Transitive via circe only; not imported by FPP code."),
    "scala-parser-combinators": ("Pidgin or Superpower (NuGet)", "partial",
                                 "RegexParsers/Positional lexer+parser must be rewritten; no API-compatible port."),
    "scala-xml": ("System.Xml.Linq (LINQ to XML)", "direct", "Used by fpp-from-xml (XmlFppWriter)."),
    "scala3-library": ("no equivalent (language runtime; BCL + System.Collections.Immutable cover the collections)", "no equivalent",
                       "Scala stdlib semantics (immutable List/Map, Option, Either) must be re-expressed in C#."),
    "scala-library": ("no equivalent (language runtime; BCL + System.Collections.Immutable cover the collections)", "no equivalent",
                      "Scala 2.13 stdlib, required by scala3-library."),
    "scalatest": ("xUnit + FluentAssertions", "direct", "AnyWordSpec-style specs (all 5 suites) -> [Fact]/[Theory]."),
    "scalactic": ("FluentAssertions", "direct", "Transitive via scalatest."),
    "sbt-assembly": ("dotnet publish -p:PublishSingleFile=true", "direct", "Build plugin (project/assembly.sbt); auto-enabled on every project (trigger = allRequirements). compiler/install assembles the fpp jars, "
                     "which GraalVM native-image (.github/actions/build-native-images), the Java wheel (.github/workflows/native-build.yml), the native release tarball (compiler/release) "
                     "and the Python launcher's `java -jar` fallback consume. Native wheels map to per-RID NativeAOT `dotnet publish`; the platform-neutral JAR wheel needs a framework-dependent `fpp.dll` run via `dotnet`."),
}
SCALATEST_MODULE = re.compile(r"^scalatest-")
IMPORT_TO_ARTIFACT = [
    ("io.circe.generic", "circe-generic"), ("io.circe.parser", "circe-parser"),
    ("io.circe", "circe-core"), ("scopt", "scopt"), ("scala.util.parsing", "scala-parser-combinators"),
    ("scala.xml", "scala-xml"), ("org.scalatest.wordspec", "scalatest-wordspec"), ("org.scalatest", "scalatest"), ("cats", "cats-core"),
]

# C# guidance per construct (shown in the doc next to the scalameta counts).
CONSTRUCT_NOTES = {
    "implicit_modifier": ("Implicits / givens", "Explicit parameters, DI, or static abstract interface members", "high"),
    "given_instance": ("Implicits / givens", "Static abstract interface members", "high"),
    "given_alias": ("Implicits / givens", "Static abstract interface members", "high"),
    "using_clause_param": ("Implicits / givens", "Explicit parameter", "medium"),
    "using_call_site": ("Implicits / givens", "Explicit argument", "low"),
    "summon_or_implicitly": ("Implicits / givens", "Explicit lookup", "medium"),
    "extension_group": ("Implicits / givens", "C# extension methods", "low"),
    "context_bound": ("Type classes", "Generic constraint on static abstract interface", "high"),
    "higher_kinded_type_param": ("Type classes", "no equivalent (no HKT in C#)", "high"),
    "circe_derive_call": ("Type classes", "JsonConverter<T> / source-generated context", "medium"),
    "circe_generic_derivation_import": ("Type classes", "JsonSerializerContext source generation", "medium"),
    "sealed_trait": ("Sealed ADTs", "abstract record + sealed derived records", "medium"),
    "sealed_class": ("Sealed ADTs", "abstract record + sealed derived records", "medium"),
    "sealed_family_types": ("Sealed ADTs", "Type count in sealed hierarchies (records to write)", "medium"),
    "case_class": ("Sealed ADTs", "record / record struct", "low"),
    "case_object": ("Sealed ADTs", "singleton record or enum member", "low"),
    "enum": ("Sealed ADTs", "enum or abstract record hierarchy", "low"),
    "enum_case": ("Sealed ADTs", "enum member / derived record", "low"),
    "match_expression": ("Pattern matching", "switch expression", "medium"),
    "match_case_clause": ("Pattern matching", "switch arm", "medium"),
    "match_on_sealed_family": ("Pattern matching", "switch on record hierarchy (no compiler exhaustiveness check)", "high"),
    "match_on_sealed_family_nested_only": ("Pattern matching", "switch on a container (Option, tuple) with nested record patterns", "medium"),
    "case_on_sealed_family_member": ("Pattern matching", "type/positional pattern on record", "high"),
    "extractor_pattern": ("Pattern matching", "positional pattern (Deconstruct)", "medium"),
    "partial_function_literal": ("Pattern matching", "lambda + switch expression", "medium"),
    "custom_extractor_unapply": ("Pattern matching", "Deconstruct method", "medium"),
    "for_comprehension_yield": ("Monadic code", "LINQ query / explicit Result chaining", "high"),
    "result_alias_type_ref": ("Monadic code", "Result<T, Error> type (hand-written or LanguageExt)", "high"),
    "either_type_ref": ("Monadic code", "Result<T, TError> (left payloads vary, e.g. Error or List[Symbol])", "medium"),
    "option_type_ref": ("Monadic code", "Nullable reference types; nested Option[Option[T]] needs an explicit Option<T> type", "low"),
    "future_or_ec_ref": ("Futures / effects", "Task<T> / async-await", "medium"),
    "effect_type_ref": ("Futures / effects", "Task<T>", "high"),
    "scala_concurrent_import": ("Futures / effects", "System.Threading.Tasks", "medium"),
    "effect_library_import": ("Futures / effects", "no equivalent for Cats Effect/ZIO/Akka semantics", "high"),
    "by_name_param": ("Other", "Func<T> parameter", "low"),
    "tuple_literal": ("Other", "ValueTuple", "low"),
    "lazy_val": ("Other", "Lazy<T>", "low"),
    "inline_modifier": ("Other", "[MethodImpl(AggressiveInlining)] / const", "low"),
    "union_type": ("Other", "no equivalent (C# has no union types)", "high"),
    "intersection_type": ("Other", "interface constraint", "medium"),
    "opaque_type": ("Other", "readonly record struct wrapper", "low"),
    "xml_literal": ("Other", "XElement construction", "low"),
    "multiple_mixins": ("Other", "interfaces with default methods; stacked `super` calls (trait linearization) need explicit delegation", "medium"),
    "self_type": ("Other", "no equivalent", "high"),
    "tailrec_annotation": ("Other", "loop rewrite (no guaranteed TCO in C#)", "medium"),
}


def run(cmd, cwd=REPO, check=True):
    p = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if check and p.returncode != 0:
        sys.exit(f"command failed: {' '.join(cmd)}\n{p.stderr}\n{p.stdout[-4000:]}")
    return p.stdout


def tracked(paths, exclude=(), suffix=None):
    files = run(["git", "ls-files", "--", *paths]).splitlines()
    files = [f for f in files if not any(f.startswith(e) for e in exclude)]
    return [f for f in files if suffix is None or f.endswith(suffix)]


# ---------------------------------------------------------------- sbt
def sbt_inventory():
    with tempfile.TemporaryDirectory() as tmp:
        plugin = Path(tmp) / "plugins.sbt"
        plugin.write_text("addDependencyTreePlugin\n")
        # "show <p>/name" prints a plain line that separates the "* dep" lists.
        cmds = ["projects", "set root / aggregate := false",
                "show lib/projectDependencies", "show fpp/projectDependencies"]
        for proj in SBT_PROJECTS:
            cmds += [f"show {proj}/name", f"show {proj}/libraryDependencies"]
        for proj in SBT_PROJECTS:
            for cfg in ("Compile", "Test"):
                stem = f"{proj}-{cfg.lower()}"
                cmds.append(f"{proj}/{cfg}/dependencyList/toFile {STAGE_DIR}/dependency-list-{stem}.txt -f")
                cmds.append(f"{proj}/{cfg}/dependencyTree/toFile {STAGE_DIR}/dependency-tree-{stem}.txt -f")
        cmds += ["reload plugins", "show libraryDependencies"]
        out = run([SBT, "-batch", "-no-colors", *SBT_EXTRA, f"--addPluginSbtFile={plugin}", *cmds], cwd=COMPILER)
    out = "\n".join(l for l in out.splitlines() if not l.startswith("NOTE:"))
    stable = [l.replace(str(STAGE_DIR), "docs/migration/raw").replace(str(REPO) + "/", "")
              for l in out.splitlines()
              if l.startswith("[") and not l.startswith("[success] Total time")]
    (STAGE_DIR / "sbt-settings.txt").write_text("\n".join(stable) + "\n")
    return out


def parse_sbt(out):
    lines = out.splitlines()
    projects = []
    i = next(n for n, l in enumerate(lines) if l.startswith("[info] In file:"))
    for l in lines[i + 1:]:
        m = re.match(r"\[info\]\s+\*?\s*(\S+)$", l)
        if not m:
            break
        projects.append(m.group(1))

    # Settings print in command order; collect "[info] * x" groups and plain values.
    groups, cur = [], None
    for l in lines:
        if l.startswith("[info] * ") or l.startswith("[info] 	* "):
            if cur is None:
                cur = []
                groups.append(cur)
            cur.append(l.split("* ", 1)[1].strip())
        else:
            cur = None
    return projects, groups


def external(deps):
    """Drop this build's own projects (gov.nasa.jpl:*) from a dependency list."""
    return [d for d in deps if not d.startswith("gov.nasa.jpl:")]


def read_dep_list(stem):
    return [l.strip() for l in (STAGE_DIR / f"dependency-list-{stem}.txt").read_text().splitlines() if l.strip()]


def parse_tree_parents(stem):
    """Map artifact -> set of direct (depth-1) dependencies that pull it in."""
    parents = defaultdict(set)
    top = None
    for l in (STAGE_DIR / f"dependency-tree-{stem}.txt").read_text().splitlines():
        m = re.match(r"^((?:  |\| )*)\+-([^ ]+)", l)
        if not m:
            continue
        depth = len(m.group(1)) // 2
        coord = m.group(2)
        if "evicted" in l:
            continue
        if depth <= 1:
            top = coord
        else:
            parents[coord].add(top)
    return parents


def artifact_name(coord):
    g, a, *_ = coord.split(":")
    return g, re.sub(r"_(3|2\.1[23])$", "", a)


# ---------------------------------------------------------------- cloc
def cloc(files):
    if not files:
        return {}
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
        f.write("\n".join(files))
        name = f.name
    out = run(["cloc", "--json", "--quiet", "--skip-uniqueness", f"--list-file={name}"])
    os.unlink(name)
    data = json.loads(out) if out.strip() else {}
    data.pop("header", None)
    return data


# ---------------------------------------------------------------- git
class Identities:
    """Union author names and emails seen in git history so one person = one owner."""

    def __init__(self):
        self.parent = {}
        names = Counter()
        for line in run(["git", "log", "--format=%aN%x1f%aE"]).splitlines():
            n, e = line.split("\x1f")
            names[n] += 1
            self.union(("n", n), ("e", e.lower()))
        groups = defaultdict(list)
        for n, c in names.items():
            groups[self.find(("n", n))].append((" " in n, c, n))
        self.display = {root: max(v)[2] for root, v in groups.items()}

    def find(self, x):
        self.parent.setdefault(x, x)
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a, b):
        self.parent[self.find(a)] = self.find(b)

    def name(self, email):
        return self.display[self.find(("e", email.lower()))]


def git_history(ids, paths, exclude=()):
    args = ["git", "log", "--no-merges", "--format=%x1e%aE%x1f%aI", "--name-only", "--", *paths]
    commits = Counter()
    dates = []
    for rec in run(args).split("\x1e")[1:]:
        head, *files = rec.strip().splitlines()
        files = [f for f in files if f]
        if exclude and files and all(any(re.match(e, f) for e in exclude) for f in files):
            continue
        email, date = head.split("\x1f")
        commits[ids.name(email)] += 1
        dates.append(date[:10])
    return commits, (min(dates) if dates else ""), (max(dates) if dates else "")


def blame_file(path):
    out = run(["git", "blame", "--line-porcelain", "-w", "HEAD", "--", path])
    return [l[len("author-mail <"):-1] for l in out.splitlines() if l.startswith("author-mail ")]


def git_blame(ids, files):
    in_head = set(run(["git", "ls-tree", "-r", "--name-only", "HEAD", "--", *files]).splitlines()) if files else set()
    files = [f for f in files if f in in_head]
    lines = Counter()
    with ThreadPoolExecutor(max_workers=8) as pool:
        for mails in pool.map(blame_file, files):
            for m in mails:
                lines[ids.name(m)] += 1
    return lines


def top(counter, n=3):
    total = sum(counter.values()) or 1
    return "; ".join(f"{k} ({v}, {100 * v / total:.0f}%)" for k, v in counter.most_common(n))


# ---------------------------------------------------------------- scalameta
def scalameta(module_files):
    with tempfile.TemporaryDirectory() as tmp:
        args = []
        for mod, files in module_files.items():
            lst = Path(tmp) / f"{mod}.txt"
            lst.write_text("\n".join(str(REPO / f) for f in files))
            args.append(f"{mod}={lst}")
        out_dir = Path(tmp) / "out"
        run([SCALA_CLI, "run", "--server=false", str(SCRIPT_DIR / "ConstructCounter.scala"), "--", str(out_dir), *args])
        constructs = list(csv.DictReader(open(out_dir / "constructs.csv")))
        imports = list(csv.DictReader(open(out_dir / "imports.csv")))
        import_files = list(csv.DictReader(open(out_dir / "import-files.csv")))
    failed = sum(int(r["count"]) for r in constructs if r["construct"] == "files_parse_failed")
    if failed:
        sys.exit(f"scalameta failed to parse {failed} file(s); counts would be incomplete. Run ConstructCounter.scala directly to see which.")
    return constructs, imports, import_files


# ---------------------------------------------------------------- main
def main():
    sha = run(["git", "rev-parse", "HEAD"]).strip()
    if run(["git", "status", "--porcelain", "--untracked-files=no", "--", "compiler", "python"]).strip():
        sha += " (with uncommitted changes under compiler/ or python/)"
    check_markers()
    sbt_out = sbt_inventory()
    projects, groups = parse_sbt(sbt_out)
    proj_deps = {"lib": [], "fpp": []}
    for l in sbt_out.splitlines():
        m = re.match(r"\[info\] \* gov\.nasa\.jpl:(\w+):", l)
        if m:
            proj_deps["fpp"].append(m.group(1))
    lib_groups = [g for g in groups if any(d.startswith("org.scala-lang:scala3-library") for d in g)]
    if len(lib_groups) != len(SBT_PROJECTS):
        sys.exit(f"expected {len(SBT_PROJECTS)} libraryDependencies lists in sbt output, got {len(lib_groups)}")
    direct_by_proj = dict(zip(SBT_PROJECTS, lib_groups))
    plugin_deps = next(g for g in groups if any("sbt-assembly" in d for d in g))

    dep = {f"{p}-{c}": read_dep_list(f"{p}-{c}") for p in SBT_PROJECTS for c in ("compile", "test")}
    trees = {k: parse_tree_parents(k) for k in dep}

    ids = Identities()
    module_rows, scala_sets = [], {}
    for m in MODULES:
        excl = m.get("exclude", [])
        all_files = tracked(m["paths"], excl)
        main_scala = tracked(m["main"], excl, ".scala") if m["main"] else []
        test_scala = tracked(m["test"], excl, ".scala") if m["test"] else []
        loc_all = cloc(all_files)
        loc_main = cloc(main_scala).get("Scala", {})
        loc_test = cloc(test_scala).get("Scala", {})
        commits, first, last = git_history(ids, m.get("history_paths", m["paths"]), m.get("history_exclude", excl))
        blame_targets = tracked(m["blame"]) if m["blame"] else (main_scala + test_scala)
        blame = git_blame(ids, blame_targets)
        if main_scala:
            scala_sets[m["module"]] = main_scala
        if test_scala:
            scala_sets[m["module"] + "-test"] = test_scala
        proj = m["sbt_project"]
        direct = [d for d in direct_by_proj.get(proj, []) if not d.startswith("org.scala-lang:scala3-library")]
        if proj:
            direct += [d.split(" ")[0] for d in plugin_deps if ":scala-library:" not in d]
        langs = {k: v["code"] for k, v in loc_all.items() if k != "SUM"}
        module_rows.append({
            "module": m["module"],
            "sbt_project": proj or "(not an sbt project)",
            "base_dir": m["base_dir"],
            "depends_on_projects": {
                "root": "aggregates: lib, fpp (no sources; inherits shared libraryDependencies)", "fpp": "lib",
                "fpp-tool-test-harnesses": "fpp (runs the installed fpp-* CLI wrappers)",
                "python-launcher": "fpp (packaged binary or JAR)",
            }.get(m["module"], ""),
            "tracked_files": len(all_files),
            "code_loc_all_languages": loc_all.get("SUM", {}).get("code", 0),
            "scala_files_main": loc_main.get("nFiles", 0),
            "scala_code_loc_main": loc_main.get("code", 0),
            "scala_comment_loc_main": loc_main.get("comment", 0),
            "scala_files_test": loc_test.get("nFiles", 0),
            "scala_code_loc_test": loc_test.get("code", 0),
            "code_loc_by_language": "; ".join(f"{k}:{v}" for k, v in sorted(langs.items(), key=lambda kv: -kv[1])),
            "direct_compile_libraries": "; ".join(d for d in direct if not d.endswith(":test")),
            "direct_test_libraries": "; ".join(d.rsplit(":", 1)[0] for d in direct if d.endswith(":test")),
            "resolved_compile_artifacts": len(external(dep[f"{proj}-compile"])) if proj else "",
            "resolved_test_artifacts": len(external(dep[f"{proj}-test"])) if proj else "",
            "commits": sum(commits.values()),
            "distinct_authors": len(commits),
            "first_commit": first,
            "last_commit": last,
            "owners_by_commits": top(commits),
            "owners_by_current_lines": top(blame),
            "blamed_files": len(blame_targets),
        })

    constructs, imports, import_files = scalameta(scala_sets)

    # Library rows: union of every artifact sbt resolved for lib/fpp, Compile and Test.
    lib_rows = {}
    for key, coords in dep.items():
        proj, cfg = key.split("-")
        for c in coords:
            g, a = artifact_name(c)
            if g == "gov.nasa.jpl":
                continue
            row = lib_rows.setdefault((g, a), {"group": g, "artifact": a, "version": c.split(":")[2],
                                               "scopes": set(), "modules": set(), "pulled_in_by": set()})
            row["scopes"].add(cfg)
            row["modules"].add(proj)
            for parent in trees[key].get(c, ()):
                if not parent.startswith("gov.nasa.jpl"):
                    row["pulled_in_by"].add(artifact_name(parent)[1])
    for p in plugin_deps:
        g, a, v = p.split(" ")[0].split(":")[:3]
        if a == "scala-library":
            continue
        lib_rows[(g, a)] = {"group": g, "artifact": a, "version": v, "scopes": {"sbt plugin"},
                            "modules": set(SBT_PROJECTS), "pulled_in_by": set()}

    def artifact_of(ref):
        return next((a for pre, a in IMPORT_TO_ARTIFACT if ref == pre or ref.startswith(pre + ".")), None)

    usage = defaultdict(lambda: defaultdict(lambda: [0, set()]))
    for r in imports:
        art = artifact_of(r["import_ref"])
        if art:
            usage[art][r["module"]][0] += int(r["import_statements"])
    for r in import_files:
        art = artifact_of(r["import_ref"])
        if art:
            usage[art][r["module"]][1].add(r["file"])
    direct_artifacts = {artifact_name(d)[1] for g in direct_by_proj.values() for d in g if d} | {"sbt-assembly"}

    library_out = []
    for (g, a), r in sorted(lib_rows.items(), key=lambda kv: (kv[0][1] not in direct_artifacts, kv[0])):
        key = "scalatest" if SCALATEST_MODULE.match(a) else a
        eq, fit, note = DOTNET.get(key, ("UNMAPPED", "UNMAPPED", ""))
        if SCALATEST_MODULE.match(a):
            note = "Transitive scalatest module."
        library_out.append({
            "group": g, "artifact": a, "version": r["version"],
            "direct_or_transitive": "direct" if a in direct_artifacts else "transitive",
            "scopes": "; ".join(sorted(r["scopes"])), "sbt_modules": "; ".join(sorted(r["modules"])),
            "pulled_in_by": "; ".join(sorted(r["pulled_in_by"] - {a})),
            "import_statements": "; ".join(f"{m}:{v[0]}" for m, v in sorted(usage[a].items())),
            "files_importing": "; ".join(f"{m}:{len(v[1])}" for m, v in sorted(usage[a].items())),
            "dotnet_equivalent": eq, "fit": fit, "notes": note,
        })

    write_csv(OUT_DIR / "scala-to-dotnet-modules.csv", module_rows)
    write_csv(OUT_DIR / "scala-to-dotnet-libraries.csv", library_out)
    mods = list(scala_sets)
    wide = defaultdict(dict)
    for r in constructs:
        wide[r["construct"]][r["module"]] = int(r["count"])
    construct_out = []
    for k, v in wide.items():
        cat, cs, risk = CONSTRUCT_NOTES.get(k, ("Other", "", ""))
        construct_out.append({"category": cat, "construct": k, **{m: v.get(m, 0) for m in mods},
                              "total": sum(v.values()), "csharp_approach": cs, "migration_risk": risk})
    construct_out.sort(key=lambda r: (r["category"], r["construct"]))
    write_csv(OUT_DIR / "scala-to-dotnet-constructs.csv", construct_out)
    write_csv(OUT_DIR / "scala-to-dotnet-imports.csv", imports)

    tool_versions = {
        "sbt": re.search(r"welcome to sbt (\S+)", sbt_out).group(1),
        "cloc": run(["cloc", "--version"]).strip(),
        "git": run(["git", "--version"]).strip().split()[-1],
        "scalameta": re.search(r"scalameta:([\d.]+)", (SCRIPT_DIR / "ConstructCounter.scala").read_text()).group(1),
    }
    update_doc(sha, projects, module_rows, library_out, construct_out, mods, tool_versions)
    shutil.copytree(STAGE_DIR, RAW_DIR, dirs_exist_ok=True)
    print(f"analysed {sha}; sbt projects: {projects}")


def write_csv(path, rows):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def md_table(rows, cols, headers=None):
    headers = headers or cols
    out = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(cols)]
    for r in rows:
        out.append("| " + " | ".join(str(r[c]).replace("|", "\\|").replace("<", "&lt;").replace(">", "&gt;")
                                     for c in cols) + " |")
    return "\n".join(out)


def findings(projects, module_rows, library_out, construct_out):
    mod = {r["module"]: r for r in module_rows}
    t = {r["construct"]: r["total"] for r in construct_out}
    sbt_rows = [r for r in module_rows if r["sbt_project"] in projects]
    main_files = sum(r["scala_files_main"] for r in sbt_rows)
    main_loc = sum(r["scala_code_loc_main"] for r in sbt_rows)
    runtime = [r for r in library_out if "sbt plugin" not in r["scopes"]]
    direct = [r for r in runtime if r["direct_or_transitive"] == "direct" and r["artifact"] != "scala3-library"]
    plugins = [r["artifact"] for r in library_out if "sbt plugin" in r["scopes"]]
    no_eq = [r["artifact"] for r in library_out if r["fit"] == "no equivalent"]
    partial = [r["artifact"] for r in library_out if r["fit"] == "partial"]
    unmapped = [r["artifact"] for r in library_out if r["fit"] == "UNMAPPED"]
    lib, fpp = mod["lib"], mod["fpp"]
    owner = lib["owners_by_current_lines"].split(";")[0].strip()
    effects = sum(t.get(k, 0) for k in ("future_or_ec_ref", "scala_concurrent_import",
                                         "effect_library_import", "effect_type_ref"))
    givens = sum(t.get(k, 0) for k in ("given_instance", "given_alias", "given_decl"))
    code = lambda xs: ", ".join(f"`{x}`" for x in xs) or "none"
    return "\n".join([
        f"- **{len(projects)} sbt projects** ({code(projects)}). `lib` holds {lib['scala_files_main']:,} of the "
        f"{main_files:,} main Scala files and {lib['scala_code_loc_main']:,} of the {main_loc:,} main Scala LOC; "
        f"`fpp` has {fpp['scala_files_main']:,} files / {fpp['scala_code_loc_main']:,} LOC. "
        f"Top `lib` owner by current lines: {owner}.",
        f"- **{len(direct)} direct libraries + {len(plugins)} sbt plugin ({code(plugins)})**, resolving to "
        f"{len(runtime)} artifacts. \"No equivalent\": {code(no_eq)}. Partial fits: {code(partial)}. "
        f"Unmapped: {code(unmapped)}.",
        f"- **Futures / effects: {effects}** references in total (`Future`/`ExecutionContext`/`scala.concurrent`, "
        f"Cats Effect/ZIO/Akka/Monix).",
        f"- **ADTs and monadic code**: {t.get('sealed_trait', 0):,} sealed traits ({t.get('sealed_family_types', 0):,} "
        f"sealed-family declarations), {t.get('match_on_sealed_family', 0):,} `match` expressions on a sealed family "
        f"(+{t.get('match_on_sealed_family_nested_only', 0):,} that reach one only through a nested pattern), "
        f"{t.get('for_comprehension_yield', 0):,} `for`/`yield` and {t.get('result_alias_type_ref', 0):,} `Result` "
        f"alias references. C# has no exhaustiveness check over record hierarchies and no `for` over `Either`.",
        f"- **Implicits / givens**: {t.get('implicit_modifier', 0):,} `implicit` modifiers, "
        f"{t.get('using_clause_param', 0):,} `using` parameter clauses, {t.get('using_call_site', 0):,} explicit "
        f"`using` arguments, {givens:,} `given` definitions; {t.get('circe_derive_call', 0):,} Circe derivation calls.",
    ])


DOC_BLOCKS = ("findings", "provenance", "modules", "owners", "module-libs", "libraries", "constructs",
              "constructs-other")


def check_markers():
    text = DOC.read_text()
    for name in DOC_BLOCKS:
        if f"<!-- BEGIN GENERATED: {name} -->" not in text or f"<!-- END GENERATED: {name} -->" not in text:
            sys.exit(f"marker for '{name}' missing in {DOC}")


def update_doc(sha, projects, module_rows, library_out, construct_out, mods, tool_versions):
    blocks = {
        "findings": findings(projects, module_rows, library_out, construct_out),
        "provenance": "\n".join([
            f"- Commit analysed: `{sha}`",
            f"- sbt projects reported by `sbt projects`: {', '.join('`'+p+'`' for p in projects)}",
            f"- Tools: sbt {tool_versions['sbt']}, cloc {tool_versions['cloc']}, git {tool_versions['git']}, "
            f"scalameta {tool_versions['scalameta']} (Scala 3 dialect)",
        ]),
        "modules": md_table(module_rows,
                            ["module", "sbt_project", "base_dir", "depends_on_projects", "scala_files_main",
                             "scala_code_loc_main", "scala_files_test", "scala_code_loc_test",
                             "code_loc_all_languages", "commits", "distinct_authors", "last_commit"],
                            ["Module", "sbt project", "Base dir", "Project deps", "Scala files (main)",
                             "Scala LOC (main)", "Scala files (test)", "Scala LOC (test)",
                             "LOC all languages", "Commits", "Authors", "Last commit"]),
        "owners": md_table(module_rows, ["module", "owners_by_commits", "owners_by_current_lines"],
                           ["Module", "Top owners by commits (all time)", "Top owners by current lines (git blame)"]),
        "module-libs": md_table(module_rows, ["module", "direct_compile_libraries", "direct_test_libraries",
                                              "resolved_compile_artifacts", "resolved_test_artifacts"],
                                ["Module", "Direct compile/plugin libraries", "Direct test libraries",
                                 "Resolved compile artifacts", "Resolved test artifacts"]),
        "libraries": md_table(library_out, ["artifact", "version", "direct_or_transitive", "scopes",
                                            "pulled_in_by", "files_importing", "dotnet_equivalent", "fit", "notes"],
                              ["Artifact", "Version", "Direct?", "Scope", "Pulled in by", "Files importing",
                               ".NET 8 equivalent", "Fit", "Notes"]),
        "constructs": md_table([r for r in construct_out if r["construct"] in CONSTRUCT_NOTES],
                               ["category", "construct", *mods, "total", "csharp_approach", "migration_risk"],
                               ["Category", "Construct", *mods, "Total", "C# approach", "Risk"]),
        "constructs-other": md_table([r for r in construct_out if r["construct"] not in CONSTRUCT_NOTES],
                                     ["construct", *mods, "total"], ["Construct", *mods, "Total"]),
    }
    text = DOC.read_text()
    for name, body in blocks.items():
        pat = re.compile(rf"(<!-- BEGIN GENERATED: {name} -->\n).*?(<!-- END GENERATED: {name} -->)", re.S)
        if not pat.search(text):
            sys.exit(f"marker for '{name}' missing in {DOC}")
        text = pat.sub(lambda m: m.group(1) + body + "\n" + m.group(2), text)
    DOC.write_text(text)


if __name__ == "__main__":
    main()
