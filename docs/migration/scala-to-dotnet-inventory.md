# FPP compiler: Scala to .NET 8 inventory (SCN-2)

Inventory of the Scala/sbt code in this repository, as input to the Scala to .NET 8 / C# migration plan (SCN-1).
All tables between `BEGIN GENERATED` / `END GENERATED` markers are written by
[`scripts/inventory.py`](scripts/inventory.py) from tool output; nothing in them is estimated.
The same data is in CSV next to this file:

- [`scala-to-dotnet-modules.csv`](scala-to-dotnet-modules.csv): one row per module (LOC, owners, libraries, git stats)
- [`scala-to-dotnet-libraries.csv`](scala-to-dotnet-libraries.csv): one row per resolved artifact with its .NET 8 mapping
- [`scala-to-dotnet-constructs.csv`](scala-to-dotnet-constructs.csv): construct counts per module
- [`scala-to-dotnet-imports.csv`](scala-to-dotnet-imports.csv): import references per module (used for "files importing")
- [`raw/`](raw/): unedited sbt `dependencyList` / `dependencyTree` / settings output

## Findings

<!-- BEGIN GENERATED: findings -->
- **3 sbt projects** (`fpp`, `lib`, `root`). `lib` holds 236 of the 249 main Scala files and 35,344 of the 36,517 main Scala LOC; `fpp` has 13 files / 1,173 LOC. Top `lib` owner by current lines: Rob Bocchino (28272, 64%).
- **7 direct libraries + 1 sbt plugin (`sbt-assembly`)**, resolving to 28 artifacts. "No equivalent": `scala3-library`, `cats-core`, `cats-kernel`. Partial fits: `circe-core`, `circe-generic`, `scala-parser-combinators`. Unmapped: none.
- **Futures / effects: 0** references in total (`Future`/`ExecutionContext`/`scala.concurrent`, Cats Effect/ZIO/Akka/Monix).
- **ADTs and monadic code**: 83 sealed traits (782 sealed-family declarations), 324 `match` expressions on a sealed family (+66 that reach one only through a nested pattern), 420 `for`/`yield` and 415 `Result` alias references. C# has no exhaustiveness check over record hierarchies and no `for` over `Either`.
- **Implicits / givens**: 92 `implicit` modifiers, 2 `using` parameter clauses, 11 explicit `using` arguments, 0 `given` definitions; 16 Circe derivation calls.
<!-- END GENERATED: findings -->

<!-- BEGIN GENERATED: provenance -->
- Commit analysed: `c8685d33a15e432f168f2afc72d9a9e1ea0f2315`
- sbt projects reported by `sbt projects`: `fpp`, `lib`, `root`
- Tools: sbt 1.10.11, cloc 1.90, git 2.34.1, scalameta 4.9.9 (Scala 3 dialect)
<!-- END GENERATED: provenance -->

## Modules
<!-- BEGIN GENERATED: modules -->
| Module | sbt project | Base dir | Project deps | Scala files (main) | Scala LOC (main) | Scala files (test) | Scala LOC (test) | LOC all languages | Commits | Authors | Last commit |
|---|---|---|---|---|---|---|---|---|---|---|---|
| root | root | compiler | aggregates: lib, fpp (no sources; inherits shared libraryDependencies) | 0 | 0 | 0 | 0 | 35 | 37 | 5 | 2025-09-04 |
| lib | lib | compiler/lib |  | 236 | 35344 | 9 | 1631 | 41223 | 2737 | 23 | 2026-01-13 |
| fpp | fpp | compiler/tools/fpp | lib | 13 | 1173 | 0 | 0 | 1173 | 171 | 7 | 2025-10-21 |
| fpp-tool-test-harnesses | (not an sbt project) | compiler/tools/fpp-* | fpp (runs the installed fpp-* CLI wrappers) | 0 | 0 | 0 | 0 | 401442 | 2023 | 20 | 2026-01-13 |
| python-launcher | (not an sbt project) | python | fpp (packaged binary or JAR) | 0 | 0 | 0 | 0 | 24 | 1 | 1 | 2025-10-08 |
<!-- END GENERATED: modules -->

## Owners
<!-- BEGIN GENERATED: owners -->
| Module | Top owners by commits (all time) | Top owners by current lines (git blame) |
|---|---|---|
| root | Rob Bocchino (25, 68%); Elliot Fayman (5, 14%); Nicolas Rouquette (3, 8%) | Rob Bocchino (31, 72%); Elliot Fayman (4, 9%); Andrei Tumbar (3, 7%) |
| lib | Rob Bocchino (2014, 74%); Tiffany Chieu (202, 7%); Justine West (119, 4%) | Rob Bocchino (28272, 64%); Tiffany Chieu (7954, 18%); Andrei Tumbar (3856, 9%) |
| fpp | Rob Bocchino (108, 63%); Elliot Fayman (27, 16%); Justine West (13, 8%) | Rob Bocchino (885, 68%); Justine West (193, 15%); Andrei Tumbar (111, 8%) |
| fpp-tool-test-harnesses | Rob Bocchino (1467, 73%); Andrei Tumbar (116, 6%); Justine West (110, 5%) |  |
| python-launcher | M Starch (1, 100%) |  |
<!-- END GENERATED: owners -->

## Libraries per module
<!-- BEGIN GENERATED: module-libs -->
| Module | Direct compile/plugin libraries | Direct test libraries | Resolved compile artifacts | Resolved test artifacts |
|---|---|---|---|---|
| root | com.github.scopt:scopt:4.0.1; io.circe:circe-core:0.14.3; io.circe:circe-generic:0.14.3; io.circe:circe-parser:0.14.3; org.scala-lang.modules:scala-parser-combinators:2.1.1; org.scala-lang.modules:scala-xml:2.1.0; com.eed3si9n:sbt-assembly:1.2.0 | org.scalatest:scalatest:3.2.12 | 12 | 28 |
| lib | com.github.scopt:scopt:4.0.1; io.circe:circe-core:0.14.3; io.circe:circe-generic:0.14.3; io.circe:circe-parser:0.14.3; org.scala-lang.modules:scala-parser-combinators:2.1.1; org.scala-lang.modules:scala-xml:2.1.0; com.eed3si9n:sbt-assembly:1.2.0 | org.scalatest:scalatest:3.2.12 | 12 | 28 |
| fpp | com.github.scopt:scopt:4.0.1; io.circe:circe-core:0.14.3; io.circe:circe-generic:0.14.3; io.circe:circe-parser:0.14.3; org.scala-lang.modules:scala-parser-combinators:2.1.1; org.scala-lang.modules:scala-xml:2.1.0; com.eed3si9n:sbt-assembly:1.2.0 | org.scalatest:scalatest:3.2.12 | 12 | 28 |
| fpp-tool-test-harnesses |  |  |  |  |
| python-launcher |  |  |  |  |
<!-- END GENERATED: module-libs -->

## Library to .NET mapping
<!-- BEGIN GENERATED: libraries -->
| Artifact | Version | Direct? | Scope | Pulled in by | Files importing | .NET 8 equivalent | Fit | Notes |
|---|---|---|---|---|---|---|---|---|
| sbt-assembly | 1.2.0 | direct | sbt plugin |  |  | dotnet publish -p:PublishSingleFile=true | direct | Build plugin (project/assembly.sbt); auto-enabled on every project (trigger = allRequirements). compiler/install assembles the fpp jars, which GraalVM native-image (.github/actions/build-native-images), the Java wheel (.github/workflows/native-build.yml), the native release tarball (compiler/release) and the Python launcher's `java -jar` fallback consume. Native wheels map to per-RID NativeAOT `dotnet publish`; the platform-neutral JAR wheel needs a framework-dependent `fpp.dll` run via `dotnet`. |
| scopt | 4.0.1 | direct | compile; test |  | fpp:13; lib:1 | System.CommandLine (NuGet) | direct | OParser builder DSL -&gt; RootCommand/Option&lt;T&gt;; 13 tool entry points to port. |
| circe-core | 0.14.3 | direct | compile; test | circe-generic; circe-parser | lib:6 | System.Text.Json | partial | Encoder/Decoder type classes -&gt; JsonConverter&lt;T&gt;; Json AST -&gt; JsonNode. |
| circe-generic | 0.14.3 | direct | compile; test |  | lib:3 | System.Text.Json source generator + [JsonPolymorphic]/[JsonDerivedType] | partial | Compile-time derivation for sealed ADTs. Circe wraps each variant as {"Variant": {...}} (see fpp-to-json fixtures); [JsonPolymorphic] uses a discriminator property instead, so keeping the JSON shape needs hand-written converters per hierarchy. |
| circe-parser | 0.14.3 | direct | compile; test |  |  | System.Text.Json (JsonDocument / JsonNode.Parse) | direct |  |
| scala3-library | 3.1.3 | direct | compile; test | circe-core; circe-generic; circe-parser; scala-parser-combinators; scala-xml; scalatest; scopt |  | no equivalent (language runtime; BCL + System.Collections.Immutable cover the collections) | no equivalent | Scala stdlib semantics (immutable List/Map, Option, Either) must be re-expressed in C#. |
| scala-parser-combinators | 2.1.1 | direct | compile; test |  | lib:8 | Pidgin or Superpower (NuGet) | partial | RegexParsers/Positional lexer+parser must be rewritten; no API-compatible port. |
| scala-xml | 2.1.0 | direct | compile; test | scalatest | lib:6 | System.Xml.Linq (LINQ to XML) | direct | Used by fpp-from-xml (XmlFppWriter). |
| scalatest | 3.2.12 | direct | test |  |  | xUnit + FluentAssertions | direct | AnyWordSpec-style specs (all 5 suites) -&gt; [Fact]/[Theory]. |
| circe-jawn | 0.14.3 | transitive | compile; test | circe-parser |  | System.Text.Json (Utf8JsonReader) | direct | Transitive (circe-parser backend); no direct use. |
| circe-numbers | 0.14.3 | transitive | compile; test | circe-core; circe-generic; circe-parser |  | System.Decimal / System.Numerics.BigInteger | direct | Transitive; no direct use. |
| scalactic | 3.2.12 | transitive | test | scalatest |  | FluentAssertions | direct | Transitive via scalatest. |
| scalatest-compatible | 3.2.12 | transitive | test | scalatest |  | xUnit + FluentAssertions | direct | Transitive scalatest module. |
| scalatest-core | 3.2.12 | transitive | test | scalatest |  | xUnit + FluentAssertions | direct | Transitive scalatest module. |
| scalatest-diagrams | 3.2.12 | transitive | test | scalatest |  | xUnit + FluentAssertions | direct | Transitive scalatest module. |
| scalatest-featurespec | 3.2.12 | transitive | test | scalatest |  | xUnit + FluentAssertions | direct | Transitive scalatest module. |
| scalatest-flatspec | 3.2.12 | transitive | test | scalatest |  | xUnit + FluentAssertions | direct | Transitive scalatest module. |
| scalatest-freespec | 3.2.12 | transitive | test | scalatest |  | xUnit + FluentAssertions | direct | Transitive scalatest module. |
| scalatest-funspec | 3.2.12 | transitive | test | scalatest |  | xUnit + FluentAssertions | direct | Transitive scalatest module. |
| scalatest-funsuite | 3.2.12 | transitive | test | scalatest |  | xUnit + FluentAssertions | direct | Transitive scalatest module. |
| scalatest-matchers-core | 3.2.12 | transitive | test | scalatest |  | xUnit + FluentAssertions | direct | Transitive scalatest module. |
| scalatest-mustmatchers | 3.2.12 | transitive | test | scalatest |  | xUnit + FluentAssertions | direct | Transitive scalatest module. |
| scalatest-propspec | 3.2.12 | transitive | test | scalatest |  | xUnit + FluentAssertions | direct | Transitive scalatest module. |
| scalatest-refspec | 3.2.12 | transitive | test | scalatest |  | xUnit + FluentAssertions | direct | Transitive scalatest module. |
| scalatest-shouldmatchers | 3.2.12 | transitive | test | scalatest |  | xUnit + FluentAssertions | direct | Transitive scalatest module. |
| scalatest-wordspec | 3.2.12 | transitive | test | scalatest | lib-test:5 | xUnit + FluentAssertions | direct | Transitive scalatest module. |
| cats-core | 2.8.0 | transitive | compile; test | circe-core; circe-generic; circe-parser |  | no equivalent (LanguageExt.Core is the nearest third-party option) | no equivalent | Transitive via circe only; not imported by FPP code. |
| cats-kernel | 2.8.0 | transitive | compile; test | circe-core; circe-generic; circe-parser |  | no equivalent (LanguageExt.Core is the nearest third-party option) | no equivalent | Transitive via circe only; not imported by FPP code. |
| jawn-parser | 1.4.0 | transitive | compile; test | circe-parser |  | System.Text.Json (Utf8JsonReader) | direct | Transitive; no direct use. |
<!-- END GENERATED: libraries -->

## Scala-specific constructs per module
<!-- BEGIN GENERATED: constructs -->
| Category | Construct | lib | lib-test | fpp | Total | C# approach | Risk |
|---|---|---|---|---|---|---|---|
| Futures / effects | effect_library_import | 0 | 0 | 0 | 0 | no equivalent for Cats Effect/ZIO/Akka semantics | high |
| Futures / effects | effect_type_ref | 0 | 0 | 0 | 0 | Task&lt;T&gt; | high |
| Futures / effects | future_or_ec_ref | 0 | 0 | 0 | 0 | Task&lt;T&gt; / async-await | medium |
| Futures / effects | scala_concurrent_import | 0 | 0 | 0 | 0 | System.Threading.Tasks | medium |
| Implicits / givens | extension_group | 0 | 0 | 0 | 0 | C# extension methods | low |
| Implicits / givens | given_alias | 0 | 0 | 0 | 0 | Static abstract interface members | high |
| Implicits / givens | given_instance | 0 | 0 | 0 | 0 | Static abstract interface members | high |
| Implicits / givens | implicit_modifier | 92 | 0 | 0 | 92 | Explicit parameters, DI, or static abstract interface members | high |
| Implicits / givens | summon_or_implicitly | 0 | 0 | 0 | 0 | Explicit lookup | medium |
| Implicits / givens | using_call_site | 2 | 9 | 0 | 11 | Explicit argument | low |
| Implicits / givens | using_clause_param | 2 | 0 | 0 | 2 | Explicit parameter | medium |
| Monadic code | either_type_ref | 2 | 0 | 0 | 2 | Result&lt;T, TError&gt; (left payloads vary, e.g. Error or List[Symbol]) | medium |
| Monadic code | for_comprehension_yield | 397 | 0 | 23 | 420 | LINQ query / explicit Result chaining | high |
| Monadic code | option_type_ref | 352 | 0 | 15 | 367 | Nullable reference types; nested Option[Option[T]] needs an explicit Option&lt;T&gt; type | low |
| Monadic code | result_alias_type_ref | 401 | 0 | 14 | 415 | Result&lt;T, Error&gt; type (hand-written or LanguageExt) | high |
| Other | by_name_param | 3 | 0 | 0 | 3 | Func&lt;T&gt; parameter | low |
| Other | inline_modifier | 5 | 0 | 0 | 5 | [MethodImpl(AggressiveInlining)] / const | low |
| Other | intersection_type | 0 | 0 | 0 | 0 | interface constraint | medium |
| Other | lazy_val | 72 | 0 | 0 | 72 | Lazy&lt;T&gt; | low |
| Other | multiple_mixins | 34 | 0 | 0 | 34 | interfaces with default methods; stacked `super` calls (trait linearization) need explicit delegation | medium |
| Other | opaque_type | 0 | 0 | 0 | 0 | readonly record struct wrapper | low |
| Other | self_type | 0 | 0 | 0 | 0 | no equivalent | high |
| Other | tailrec_annotation | 12 | 0 | 0 | 12 | loop rewrite (no guaranteed TCO in C#) | medium |
| Other | tuple_literal | 470 | 164 | 1 | 635 | ValueTuple | low |
| Other | union_type | 11 | 0 | 0 | 11 | no equivalent (C# has no union types) | high |
| Other | xml_literal | 0 | 0 | 0 | 0 | XElement construction | low |
| Pattern matching | case_on_sealed_family_member | 1023 | 0 | 36 | 1059 | type/positional pattern on record | high |
| Pattern matching | custom_extractor_unapply | 0 | 0 | 0 | 0 | Deconstruct method | medium |
| Pattern matching | extractor_pattern | 1177 | 42 | 18 | 1237 | positional pattern (Deconstruct) | medium |
| Pattern matching | match_case_clause | 2354 | 27 | 108 | 2489 | switch arm | medium |
| Pattern matching | match_expression | 786 | 13 | 38 | 837 | switch expression | medium |
| Pattern matching | match_on_sealed_family | 316 | 0 | 8 | 324 | switch on record hierarchy (no compiler exhaustiveness check) | high |
| Pattern matching | match_on_sealed_family_nested_only | 60 | 6 | 0 | 66 | switch on a container (Option, tuple) with nested record patterns | medium |
| Pattern matching | partial_function_literal | 271 | 0 | 1 | 272 | lambda + switch expression | medium |
| Sealed ADTs | case_class | 573 | 0 | 13 | 586 | record / record struct | low |
| Sealed ADTs | case_object | 174 | 0 | 2 | 176 | singleton record or enum member | low |
| Sealed ADTs | enum | 3 | 0 | 0 | 3 | enum or abstract record hierarchy | low |
| Sealed ADTs | enum_case | 141 | 0 | 0 | 141 | enum member / derived record | low |
| Sealed ADTs | sealed_class | 0 | 0 | 0 | 0 | abstract record + sealed derived records | medium |
| Sealed ADTs | sealed_family_types | 779 | 0 | 3 | 782 | Type count in sealed hierarchies (records to write) | medium |
| Sealed ADTs | sealed_trait | 82 | 0 | 1 | 83 | abstract record + sealed derived records | medium |
| Type classes | circe_derive_call | 16 | 0 | 0 | 16 | JsonConverter&lt;T&gt; / source-generated context | medium |
| Type classes | circe_generic_derivation_import | 6 | 0 | 0 | 6 | JsonSerializerContext source generation | medium |
| Type classes | context_bound | 3 | 0 | 0 | 3 | Generic constraint on static abstract interface | high |
| Type classes | higher_kinded_type_param | 0 | 0 | 0 | 0 | no equivalent (no HKT in C#) | high |
<!-- END GENERATED: constructs -->

<details><summary>Other syntax counts</summary>

<!-- BEGIN GENERATED: constructs-other -->
| Construct | lib | lib-test | fpp | Total |
|---|---|---|---|---|
| abstract_class | 6 | 0 | 0 | 6 |
| abstract_type_member | 14 | 0 | 0 | 14 |
| class | 13 | 5 | 0 | 18 |
| compiletime_import | 1 | 0 | 0 | 1 |
| existential_type | 0 | 0 | 0 | 0 |
| files_parse_failed | 0 | 0 | 0 | 0 |
| files_parsed | 236 | 9 | 13 | 258 |
| for_loop | 0 | 0 | 0 | 0 |
| function_type | 128 | 0 | 3 | 131 |
| given_decl | 0 | 0 | 0 | 0 |
| given_import | 0 | 0 | 0 | 0 |
| lambda | 539 | 23 | 54 | 616 |
| language_feature_import | 2 | 0 | 0 | 2 |
| macro_def | 0 | 0 | 0 | 0 |
| match_type | 0 | 0 | 0 | 0 |
| object | 243 | 7 | 14 | 264 |
| override | 853 | 0 | 0 | 853 |
| pattern_binder | 34 | 0 | 0 | 34 |
| placeholder_lambda | 322 | 4 | 21 | 347 |
| return | 5 | 0 | 0 | 5 |
| string_interpolation | 1194 | 25 | 3 | 1222 |
| structural_refinement | 0 | 0 | 0 | 0 |
| throw | 41 | 0 | 1 | 42 |
| trait | 116 | 0 | 1 | 117 |
| try | 3 | 0 | 1 | 4 |
| tuple_type | 106 | 4 | 0 | 110 |
| type_alias | 97 | 0 | 0 | 97 |
| type_lambda | 0 | 0 | 0 | 0 |
| var | 30 | 0 | 0 | 30 |
| varargs_splice | 1 | 0 | 0 | 1 |
| variance_annotation | 1 | 0 | 0 | 1 |
<!-- END GENERATED: constructs-other -->

</details>

## Method and caveats

- **Modules.** `sbt projects` reports `root`, `lib`, `fpp`. Two non-sbt areas are listed for completeness:
  `fpp-tool-test-harnesses` (`compiler/tools/fpp-*`: shell test drivers and checked-in reference outputs,
  mostly generated C++) and `python-launcher` (`python/`). They contain no Scala.
- **LOC.** `cloc` over `git ls-files` (tracked files only). "Scala LOC (main/test)" counts code lines only, excluding comments and blanks.
  `--skip-uniqueness` is set so byte-identical files (e.g. the copied `run` scripts in the test harnesses) are all counted.
  `lib` test Scala = `compiler/lib/src/test` (8 ScalaTest files, 492 tests pass under `sbt test`) plus
  `compiler/lib/test/codegen/CppWriter/Main.scala`, a standalone driver run by shell scripts rather than sbt.
- **Owners.** "By commits" is `git log --no-merges` on the module path; one person's different names/emails are merged
  when they share a name or email in history. "By current lines" is `git blame -w HEAD` over the module's Scala files
  (for `root`: the tracked `build.sbt` and `project/` files).
  The `fpp` tools were moved into `compiler/tools/fpp` in one commit on 2025-09-04 ("Unify all FPP tools"), so its
  commit history also counts the old per-tool `compiler/tools/fpp-*/src` and `build.sbt` paths (from 2020), and those
  commits are left out of the test-harness history. Blame still attributes the moved lines to their original authors.
- **Libraries.** Direct = `libraryDependencies`; resolved = sbt `dependencyList` per project and configuration;
  "pulled in by" = depth-1 parents in `dependencyTree`. `root` declares the same libraries as `lib`/`fpp` (shared
  `settings`) but has no sources. `build.sbt` declares `scala3-library` 3.1.2; eviction resolves it to 3.1.3. sbt's `dependencyList`/`dependencyTree` omit the Scala 2.13
  `scala-library` that `scala3-library` needs at runtime; it is covered by the `scala3-library` ("no equivalent") row.
  "Files importing" = Scala files with at least one `import` of that library's packages (scalameta).
- **Constructs.** `ConstructCounter.scala` parses every main/test Scala file with scalameta's Scala 3 dialect
  (file and parse-failure counts are the `files_parsed` / `files_parse_failed` rows above) and counts AST nodes, so string or comment matches are excluded.
  `match_on_sealed_family` = a `match` whose case patterns name a type from a sealed family defined anywhere in the
  codebase (families are resolved across modules, so `fpp` matches on `lib` types count). `match_on_sealed_family_nested_only` = a `match` with no top-level sealed case that reaches a
  sealed type only inside an extractor, infix or tuple pattern (e.g. `case Some(Symbol.Constant(_))`). Names are matched by simple
  name (syntax only, no type resolution); `sealed_family_types` counts declarations that are sealed or extend a sealed-family type.
  `using_clause_param` counts `using` parameter clauses; `using_call_site` counts explicit `(using x)` arguments.
- **Provenance.** The commit line is suffixed with a warning if `compiler/` or `python/` has uncommitted changes, since
  the counts come from the working tree.

## How to reproduce

Requires JDK 17, [sbt](https://www.scala-sbt.org/), [scala-cli](https://scala-cli.virtuslab.org/), `cloc` and `git` with full history (not a shallow clone).

```sh
python3 docs/migration/scripts/inventory.py
# if Maven Central rate-limits, point sbt and coursier at a mirror, e.g.
# SBT_EXTRA_ARGS="-Dsbt.repository.config=<repos-file> -Dsbt.override.build.repos=true" \
# COURSIER_REPOSITORIES=https://maven-central.storage-download.googleapis.com/maven2 \
# python3 docs/migration/scripts/inventory.py
```

The script regenerates every CSV, `raw/`, and the generated sections of this file in place.
