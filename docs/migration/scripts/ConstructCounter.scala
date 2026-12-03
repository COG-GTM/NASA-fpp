//> using scala 2.13.14
//> using dep org.scalameta::scalameta:4.9.9

// Counts Scala-specific constructs and import roots per module using the
// scalameta Scala 3 parser (syntax only, no type resolution).
//
// Usage: scala-cli run ConstructCounter.scala -- <out-dir> <module>=<file-list> ...
// Each <file-list> is a text file with one Scala source path per line.
// Writes <out-dir>/constructs.csv, <out-dir>/imports.csv (one row per imported
// qualifier, e.g. io.circe.syntax) and <out-dir>/import-files.csv (qualifier -> file).
// Sealed families are resolved across all modules, so a match in one module on a
// type declared in another still counts.

import scala.meta._
import java.nio.file.{Files, Paths}
import scala.jdk.CollectionConverters._
import scala.collection.mutable

object ConstructCounter {

  final case class SourceFile(path: String, tree: Option[Source])

  def parse(path: String): SourceFile = {
    val text = new String(Files.readAllBytes(Paths.get(path)), "UTF-8")
    dialects.Scala3(text).parse[Source] match {
      case scala.meta.parsers.Parsed.Success(t) => SourceFile(path, Some(t))
      case _: scala.meta.parsers.Parsed.Error   => SourceFile(path, None)
    }
  }

  val constructKeys: List[String] = List(
    "abstract_class",
    "abstract_type_member",
    "by_name_param",
    "case_class",
    "case_object",
    "case_on_sealed_family_member",
    "circe_derive_call",
    "circe_generic_derivation_import",
    "class",
    "compiletime_import",
    "context_bound",
    "custom_extractor_unapply",
    "effect_library_import",
    "effect_type_ref",
    "either_type_ref",
    "enum",
    "enum_case",
    "existential_type",
    "extension_group",
    "extractor_pattern",
    "for_comprehension_yield",
    "for_loop",
    "function_type",
    "future_or_ec_ref",
    "given_alias",
    "given_decl",
    "given_import",
    "given_instance",
    "higher_kinded_type_param",
    "implicit_modifier",
    "inline_modifier",
    "intersection_type",
    "lambda",
    "language_feature_import",
    "lazy_val",
    "macro_def",
    "match_case_clause",
    "match_expression",
    "match_on_sealed_family",
    "match_on_sealed_family_nested_only",
    "match_type",
    "multiple_mixins",
    "object",
    "opaque_type",
    "option_type_ref",
    "override",
    "partial_function_literal",
    "pattern_binder",
    "placeholder_lambda",
    "result_alias_type_ref",
    "return",
    "scala_concurrent_import",
    "sealed_class",
    "sealed_trait",
    "self_type",
    "string_interpolation",
    "structural_refinement",
    "summon_or_implicitly",
    "tailrec_annotation",
    "throw",
    "trait",
    "try",
    "tuple_literal",
    "tuple_type",
    "type_alias",
    "type_lambda",
    "union_type",
    "using_call_site",
    "using_clause_param",
    "var",
    "varargs_splice",
    "variance_annotation",
    "xml_literal"
  )

  val BuiltinTypes = Set("String", "Int", "Long", "Short", "Byte", "Char", "Boolean", "Float", "Double",
    "Unit", "Any", "AnyRef", "BigInt", "BigDecimal")

  def lastName(t: Tree): Option[String] = t match {
    case n: Term.Name        => Some(n.value)
    case n: Type.Name        => Some(n.value)
    case s: Term.Select      => Some(s.name.value)
    case s: Type.Select      => Some(s.name.value)
    case a: Type.Apply       => lastName(a.tpe)
    case p: Type.Project     => Some(p.name.value)
    case _                   => None
  }

  def initNames(t: Template): List[String] = t.inits.flatMap(i => lastName(i.tpe))

  def main(args: Array[String]): Unit = {
    val outDir = Paths.get(args.head)
    Files.createDirectories(outDir)
    val modules = args.tail.toList.map { a =>
      val Array(m, list) = a.split("=", 2)
      m -> Files.readAllLines(Paths.get(list)).asScala.toList.map(_.trim).filter(_.nonEmpty)
    }

    val constructRows = mutable.ListBuffer[(String, String, Int)]()
    val importRows = mutable.ListBuffer[(String, String, Int, Int)]()
    val importFileRows = mutable.ListBuffer[(String, String, String)]()

    val parsedByModule = modules.map { case (m, files) => m -> files.map(parse) }
    val allTrees = parsedByModule.flatMap(_._2).flatMap(_.tree)

    // Pass 1: sealed roots (sealed traits/classes and enums), by simple name.
    val sealedRoots = mutable.Set[String]()
    allTrees.foreach(_.traverse {
      case d: Defn.Trait if d.mods.exists(_.is[Mod.Sealed]) => sealedRoots += d.name.value
      case d: Defn.Class if d.mods.exists(_.is[Mod.Sealed]) => sealedRoots += d.name.value
      case d: Defn.Enum => sealedRoots += d.name.value
    })
    // Pass 2: direct and transitive subtypes of sealed roots, by simple name.
    val parents = mutable.Map[String, List[String]]().withDefaultValue(Nil)
    val enumCases = mutable.Set[String]()
    allTrees.foreach(_.traverse {
      case d: Defn.Class  => parents(d.name.value) ++= initNames(d.templ)
      case d: Defn.Trait  => parents(d.name.value) ++= initNames(d.templ)
      case d: Defn.Object => parents(d.name.value) ++= initNames(d.templ)
      case d: Defn.EnumCase => enumCases += d.name.value
      case d: Defn.RepeatedEnumCase => d.cases.foreach(n => enumCases += n.value)
    })
    val sealedFamily = mutable.Set[String]() ++ sealedRoots ++ enumCases
    var changed = true
    while (changed) {
      changed = false
      for ((n, ps) <- parents if !sealedFamily(n) && ps.exists(sealedFamily)) {
        sealedFamily += n; changed = true
      }
    }

    for ((module, parsed) <- parsedByModule) {
      val trees = parsed.flatMap(_.tree)
      val c = mutable.LinkedHashMap[String, Int]().withDefaultValue(0)
      def inc(k: String, n: Int = 1): Unit = c(k) += n
      constructKeys.foreach(k => c(k) = 0)
      val imports = mutable.Map[String, Int]().withDefaultValue(0)
      val importFiles = mutable.Map[String, Set[String]]().withDefaultValue(Set.empty)

      def typeNames(t: Type): List[String] = t match {
        case Type.ApplyInfix(l, Type.Name("|" | "&"), r) => typeNames(l) ++ typeNames(r)
        case o: Type.Or                  => typeNames(o.lhs) ++ typeNames(o.rhs)
        // An unqualified built-in type (`case s: String`) is the Scala type, not a same-named family member.
        case Type.Name(n) if BuiltinTypes(n) => Nil
        case _                           => lastName(t).toList
      }
      // Types the pattern itself tests (top level of the case).
      def patTargets(p: Pat): List[String] = p match {
        case e: Pat.Extract             => lastName(e.fun).toList
        case Pat.Typed(_, tpe)          => typeNames(tpe)
        case Pat.Bind(_, inner)         => patTargets(inner)
        case Pat.Alternative(l, r)      => patTargets(l) ++ patTargets(r)
        case s: Term.Select             => List(s.name.value)
        case n: Term.Name if n.value.headOption.exists(_.isUpper) => List(n.value)
        case _                          => Nil
      }
      // Top-level targets plus those nested inside extractor, infix and tuple patterns.
      def deepTargets(p: Pat): List[String] = patTargets(p) ++ (p match {
        case e: Pat.Extract             => e.argClause.values.flatMap(deepTargets)
        case e: Pat.ExtractInfix        => deepTargets(e.lhs) ++ e.argClause.values.flatMap(deepTargets)
        case t: Pat.Tuple               => t.args.flatMap(deepTargets)
        case Pat.Bind(_, inner)         => deepTargets(inner).diff(patTargets(inner))
        case Pat.Alternative(l, r)      => deepTargets(l).diff(patTargets(l)) ++ deepTargets(r).diff(patTargets(r))
        case _                          => Nil
      })

      parsed.foreach { pf => pf.tree.foreach(_.traverse {
        case i: Importer => importFiles(i.ref.syntax) += pf.path
      }) }

      trees.foreach(_.traverse {
        // Implicits / givens
        case m: Mod.Implicit => inc("implicit_modifier")
        case _: Defn.Given => inc("given_instance")
        case _: Defn.GivenAlias => inc("given_alias")
        case m: Mod.Using => m.parent match {
          case Some(_: Term.ArgClause) => inc("using_call_site")
          case _ => inc("using_clause_param")
        }
        case Term.Apply(Term.Name("summon" | "implicitly"), _) => inc("summon_or_implicitly")
        case Term.ApplyType(Term.Name("summon" | "implicitly"), _) => inc("summon_or_implicitly")
        case _: Defn.ExtensionGroup => inc("extension_group")
        case _: Decl.Given => inc("given_decl")
        // Type-class style
        case tp: Type.Param =>
          if (tp.cbounds.nonEmpty) inc("context_bound", tp.cbounds.size)
          if (tp.tparams.nonEmpty) inc("higher_kinded_type_param")
          if (tp.mods.exists(m => m.is[Mod.Covariant] || m.is[Mod.Contravariant])) inc("variance_annotation")
        // ADTs
        case d: Defn.Trait =>
          inc("trait")
          if (d.mods.exists(_.is[Mod.Sealed])) inc("sealed_trait")
          if (initNames(d.templ).size > 1) inc("multiple_mixins")
          d.templ.self.decltpe.foreach(_ => inc("self_type"))
        case d: Defn.Class =>
          if (d.mods.exists(_.is[Mod.Case])) inc("case_class") else inc("class")
          if (d.mods.exists(_.is[Mod.Sealed])) inc("sealed_class")
          if (d.mods.exists(_.is[Mod.Abstract])) inc("abstract_class")
          if (initNames(d.templ).size > 1) inc("multiple_mixins")
          d.templ.self.decltpe.foreach(_ => inc("self_type"))
        case d: Defn.Object =>
          if (d.mods.exists(_.is[Mod.Case])) inc("case_object") else inc("object")
          if (initNames(d.templ).size > 1) inc("multiple_mixins")
        case _: Defn.Enum => inc("enum")
        case _: Defn.EnumCase => inc("enum_case")
        case d: Defn.RepeatedEnumCase => inc("enum_case", d.cases.size)
        // Pattern matching
        case m: Term.Match =>
          inc("match_expression")
          inc("match_case_clause", m.cases.size)
          val hits = m.cases.count(cs => patTargets(cs.pat).exists(sealedFamily))
          if (hits > 0) inc("match_on_sealed_family")
          else if (m.cases.exists(cs => deepTargets(cs.pat).exists(sealedFamily))) inc("match_on_sealed_family_nested_only")
          inc("case_on_sealed_family_member", hits)
        case _: Term.PartialFunction => inc("partial_function_literal")
        case _: Pat.Extract => inc("extractor_pattern")
        case _: Pat.ExtractInfix => inc("extractor_pattern")
        case _: Pat.Bind => inc("pattern_binder")
        case d: Defn.Def if d.name.value == "unapply" || d.name.value == "unapplySeq" => inc("custom_extractor_unapply")
        // Monadic / functional
        case _: Term.ForYield => inc("for_comprehension_yield")
        case _: Term.For => inc("for_loop")
        case _: Type.ByName => inc("by_name_param")
        case _: Term.Function => inc("lambda")
        case _: Term.AnonymousFunction => inc("placeholder_lambda")
        case _: Type.Function => inc("function_type")
        case _: Term.Tuple => inc("tuple_literal")
        case _: Type.Tuple => inc("tuple_type")
        case n: Type.Name if n.value == "Either" => inc("either_type_ref")
        case n: Type.Name if n.value == "Option" => inc("option_type_ref")
        case n: Type.Name if n.value == "Result" => inc("result_alias_type_ref")
        case n: Term.Name if Set("Future", "Promise", "ExecutionContext")(n.value) => inc("future_or_ec_ref")
        case n: Type.Name if Set("Future", "Promise", "ExecutionContext")(n.value) => inc("future_or_ec_ref")
        case n: Type.Name if Set("IO", "Task", "ZIO", "UIO", "URIO", "Resource", "Stream")(n.value) => inc("effect_type_ref")
        // Scala 3 / advanced types
        case _: Type.Or => inc("union_type")
        case _: Type.And => inc("intersection_type")
        case Type.ApplyInfix(_, Type.Name("|"), _) => inc("union_type")
        case Type.ApplyInfix(_, Type.Name("&"), _) => inc("intersection_type")
        case _: Type.Match => inc("match_type")
        case d: Defn.Type =>
          if (d.mods.exists(_.is[Mod.Opaque])) inc("opaque_type") else inc("type_alias")
        case _: Decl.Type => inc("abstract_type_member")
        case _: Type.Refine => inc("structural_refinement")
        case _: Type.Existential => inc("existential_type")
        case _: Type.Lambda => inc("type_lambda")
        // Modifiers / misc
        case _: Mod.Inline => inc("inline_modifier")
        case _: Mod.Lazy => inc("lazy_val")
        case _: Defn.Var => inc("var")
        case _: Mod.Override => inc("override")
        case Mod.Annot(init) if lastName(init.tpe).contains("tailrec") => inc("tailrec_annotation")
        case _: Term.Xml => inc("xml_literal")
        case _: Term.Interpolate => inc("string_interpolation")
        case _: Term.Throw => inc("throw")
        case _: Term.Try => inc("try")
        case _: Term.Return => inc("return")
        case _: Term.Repeated => inc("varargs_splice")
        case _: Defn.Macro => inc("macro_def")
        case i: Importer =>
          val full = i.ref.syntax
          imports(full) += 1
          if (full.startsWith("scala.concurrent")) inc("scala_concurrent_import")
          if (full.startsWith("cats") || full.startsWith("zio") || full.startsWith("akka") || full.startsWith("monix")) inc("effect_library_import")
          if (full.startsWith("io.circe.generic")) inc("circe_generic_derivation_import")
          if (full.startsWith("scala.compiletime")) inc("compiletime_import")
          if (full == "scala.language") inc("language_feature_import")
          i.importees.foreach {
            case _: Importee.Given | _: Importee.GivenAll => inc("given_import")
            case _ => ()
          }
        case n: Term.Name if Set("deriveEncoder", "deriveDecoder", "deriveCodec", "deriveConfiguredEncoder")(n.value) => inc("circe_derive_call")
      })

      c("files_parsed") = parsed.count(_.tree.isDefined)
      c("files_parse_failed") = parsed.count(_.tree.isEmpty)
      // Declarations in this module that are a sealed root or extend a sealed-family type.
      var familyDecls = 0
      def inFamily(mods: List[Mod], t: Template) =
        mods.exists(_.is[Mod.Sealed]) || initNames(t).exists(sealedFamily)
      trees.foreach(_.traverse {
        case d: Defn.Class if inFamily(d.mods, d.templ) => familyDecls += 1
        case d: Defn.Trait if inFamily(d.mods, d.templ) => familyDecls += 1
        case d: Defn.Object if inFamily(d.mods, d.templ) => familyDecls += 1
        case d: Defn.Enum => familyDecls += 1
        case _: Defn.EnumCase => familyDecls += 1
        case d: Defn.RepeatedEnumCase => familyDecls += d.cases.size
      })
      c("sealed_family_types") = familyDecls
      parsed.filter(_.tree.isEmpty).foreach(p => System.err.println(s"PARSE FAILED: ${p.path}"))
      c.toList.foreach { case (k, v) => constructRows += ((module, k, v)) }
      imports.toList.sortBy(-_._2).foreach { case (k, v) => importRows += ((module, k, v, importFiles(k).size)) }
      importFiles.toList.sortBy(_._1).foreach { case (k, fs) => fs.toList.sorted.foreach(f => importFileRows += ((module, k, f))) }
    }

    Files.write(outDir.resolve("constructs.csv"),
      ("module,construct,count" :: constructRows.toList.map { case (m, k, v) => s"$m,$k,$v" }).asJava)
    Files.write(outDir.resolve("imports.csv"),
      ("module,import_ref,import_statements,files" :: importRows.toList.map { case (m, k, v, f) => s"$m,\"$k\",$v,$f" }).asJava)
    Files.write(outDir.resolve("import-files.csv"),
      ("module,import_ref,file" :: importFileRows.toList.map { case (m, k, f) => s"$m,\"$k\",\"$f\"" }).asJava)
  }

}
