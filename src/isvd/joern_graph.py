"""Invoke only the trusted Joern bridge and consume its bounded graph export."""

import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic

from isvd.graph import Cancelled, Graph, GraphError, GraphNode
from isvd.source import isolated_source

_JAVA_FLAGS = {"JAVA_TOOL_OPTIONS", "JDK_JAVA_OPTIONS", "_JAVA_OPTIONS"}


def java_environment() -> dict[str, str]:
    return {key: value for key, value in os.environ.items() if key.upper() not in _JAVA_FLAGS}


class JoernExtractor:
    schema = "joern-4.0.707-ast-cfg-v1"

    def __init__(self, root: Path, timeout: float = 30, *, dependencies: bool = False):
        self.target = root / "joern" / "target"
        self.temp_root = root / ".runtime" / "joern"
        candidates = sorted((root / ".tools").glob("jdk-*/bin/java*"))
        executable = "java.exe" if os.name == "nt" else "java"
        java_home = os.environ.get("JAVA_HOME")
        default_java = str(Path(java_home) / "bin" / executable) if java_home else executable
        self.java = next((str(path) for path in candidates if path.name == executable), default_java)
        self.timeout = timeout
        self.dependencies = dependencies
        self._java_confirmed = False

    @property
    def java_ready(self) -> bool:
        if self._java_confirmed:
            return True
        try:
            version = subprocess.run([self.java, "-Xms16m", "-Xmx128m", "-version"],
                                     timeout=6, env=java_environment(),
                                     capture_output=True, text=True, check=True,
                                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.SubprocessError):
            return False
        self._java_confirmed = bool(re.search(r'version "21(?:[.+"]|$)', version.stderr + version.stdout))
        return self._java_confirmed

    def ready(self) -> bool:
        return self.java_ready and (self.target / "classes" / "isvd" / "joern" / "Export.class").is_file() and any(
            (self.target / "dependency").glob("c2cpg_3-4.0.707.jar")
        )

    def batch(self, sources: dict[str, str], cancel: Event) -> dict[str, Graph]:
        if not self.ready():
            raise GraphError("Joern is unavailable. Run the local Joern setup before scanning.")
        if not 0 < len(sources) <= 96 or any(not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", key) for key in sources):
            raise ValueError("Invalid extraction batch")
        self.temp_root.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix="scan-", dir=self.temp_root) as temp:
            work = Path(temp)
            incoming = work / "input"
            outgoing = work / "graphs.jsonl"
            incoming.mkdir()
            for key, text in sources.items():
                (incoming / f"{key}.c").write_text(isolated_source(text), encoding="utf-8", newline="")
            classpath = os.pathsep.join(str(self.target / item) for item in ("classes", "dependency/*"))
            command = [self.java, "-Xms32m", "-Xmx1536m", "-XX:ActiveProcessorCount=4", "-Dfile.encoding=UTF-8",
                       "-cp", classpath, "isvd.joern.Export", str(incoming), str(outgoing)]
            if self.dependencies:
                command.append("dependencies")
            # Java environment flags can inject arbitrary arguments. Keep the
            # subprocess configuration entirely controlled by this executable.
            env = java_environment()
            try:
                with subprocess.Popen(command, cwd=work, env=env, stdin=subprocess.DEVNULL,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                      creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as process:
                    deadline = monotonic() + self.timeout
                    while process.poll() is None:
                        if cancel.wait(0.05) or monotonic() >= deadline:
                            process.kill()
                            process.wait()
                            if cancel.is_set():
                                raise Cancelled()
                            raise GraphError("Graph extraction timed out. Try a smaller C function.")
                    if process.returncode != 0 or not outgoing.is_file():
                        raise GraphError("Joern could not extract a graph from the source.")
            except OSError as exc:
                raise GraphError("The Java runtime for Joern could not be started.") from exc
            return self._read(outgoing, sources)

    def _read(self, path: Path, sources: dict[str, str]) -> dict[str, Graph]:
        if path.stat().st_size > 96 * 1024 * 1024:
            raise GraphError("Joern returned an oversized graph export.")
        results = {}
        with path.open(encoding="utf-8") as stream:
            for line in stream:
                item = json.loads(line)
                key = item["key"]
                if key in sources:
                    try:
                        graph = Graph(self.schema, [GraphNode(*node) for node in item["nodes"]],
                                      sorted(set(tuple(edge) for edge in item["edges"])),
                                      sorted(set(tuple(edge) for edge in item.get("dependencies", []))),
                                      item.get("dependencies_ready") is True).check()
                    except GraphError:
                        continue
                    results[key] = graph
        return results
