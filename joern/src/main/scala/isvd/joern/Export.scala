package isvd.joern

import io.joern.c2cpg.{C2Cpg, Config}
import io.joern.x2cpg.X2Cpg
import io.shiftleft.codepropertygraph.generated.nodes.AstNode
import io.shiftleft.semanticcpg.language.*
import java.nio.file.{Files, Path}
import scala.util.Using
import ujson.{Arr, Obj}

object Export:
  def main(args: Array[String]): Unit =
    require(args.length == 2, "Expected private C directory and output file")
    val input = Path.of(args(0))
    val output = Path.of(args(1))
    val config = Config().withInputPath(input.toString)
    Using.resource(new C2Cpg().createCpg(config).get) { cpg =>
      X2Cpg.applyDefaultOverlays(cpg)
      Using.resource(Files.newBufferedWriter(output)) { writer =>
        val methods = cpg.method.filter(m => !m.isExternal && m.name != "<global>").l
        methods.groupBy(m => Path.of(m.filename).getFileName.toString).foreach { (file, entries) =>
          if entries.size == 1 && file.matches("[a-zA-Z0-9_-]+\\.c") then
            val method = entries.head
            val nodes = Iterator.single(method) ++ method.ast
            val selected = (nodes ++ method.cfgNode).toList.distinctBy(_.id())
            if selected.nonEmpty && selected.length <= 12000 then
              val index = selected.zipWithIndex.map { case (node, i) => (node.id(), i) }.toMap
              val edges = selected.flatMap { node =>
                (node.outE("AST") ++ node.outE("CFG")).flatMap { edge =>
                  index.get(edge.dst.id()).map(to => Arr(index(node.id()), to, edge.label))
                }.toList
              }
              if edges.size <= 70000 then
                val mapped = selected.map { node =>
                  val token = node match
                    case call: io.shiftleft.codepropertygraph.generated.nodes.Call => call.name
                    case literal: io.shiftleft.codepropertygraph.generated.nodes.Literal => literal.code
                    case control: io.shiftleft.codepropertygraph.generated.nodes.ControlStructure =>
                      control.controlStructureType
                    case _ => ""
                  val line = node match
                    case ast: AstNode => ast.lineNumber.getOrElse(0)
                    case _ => 0
                  Arr(node.label, token.take(96), line)
                }
                writer.write(ujson.write(Obj("key" -> file.stripSuffix(".c"),
                  "nodes" -> Arr.from(mapped), "edges" -> Arr.from(edges))))
                writer.newLine()
        }
      }
    }
