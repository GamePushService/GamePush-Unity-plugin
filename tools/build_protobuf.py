"""Build GamePush's Google.Protobuf.dll with Python 3.12+ and the .NET SDK.

Run python tools/build_protobuf.py [path/to/v25.1.tar.gz] from the repository.
Output goes to Builds/protobuf for testing before copying into Runtime/Native/Libs.
"""
import hashlib
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

URL = "https://codeload.github.com/protocolbuffers/protobuf/tar.gz/refs/tags/v25.1"
SHA256 = "9bd87b8280ef720d3240514f884e56a712f2218f0d693b48050c836028940a42"
OUT = Path(__file__).resolve().parents[1] / "Builds/protobuf"


def patch_sources(src):
    # Keep upstream endian handling and split-buffer paths. MemoryMarshal is
    # part of netstandard2.1, the same target as Centrifugal.Centrifuge.
    parsing = src / "ParsingPrimitives.cs"
    code = parsing.read_text(encoding="utf-8")
    for kind in ("double", "float"):
        code = code.replace(
            f"Unsafe.ReadUnaligned<{kind}>(ref MemoryMarshal.GetReference(buffer.Slice(state.bufferPos, length)))",
            f"MemoryMarshal.Read<{kind}>(buffer.Slice(state.bufferPos, length))")
    code = code.replace("Unsafe.ReadUnaligned<float>(ref MemoryMarshal.GetReference(tempSpan))",
                        "MemoryMarshal.Read<float>(tempSpan)")
    parsing.write_text(code, encoding="utf-8")

    writing = src / "WritingPrimitives.cs"
    code = writing.read_text(encoding="utf-8").replace(
        "Unsafe.WriteUnaligned(ref MemoryMarshal.GetReference(floatSpan), value)",
        "MemoryMarshal.Write(floatSpan, ref value)")
    # Route ASCII through the existing UTF-8 writer, dropping the Unsafe fast path.
    start = code.index("                if (length == value.Length) // Must be all ASCII")
    end = code.index("\n            }", start)
    code = code[:start] + "                WriteStringToBuffer(buffer, ref state, value);" + code[end:]
    start = code.index("        // Calling this method with non-ASCII")
    end = code.index("        private static int WriteStringToBuffer", start)
    writing.write_text(code[:start] + code[end:], encoding="utf-8")


def build(work, archive):
    if hashlib.sha256(archive.read_bytes()).hexdigest() != SHA256:
        raise ValueError("Unexpected protobuf v25.1 source archive")
    with tarfile.open(archive) as tar:
        tar.extractall(work, members=(m for m in tar if m.name.startswith((
            "protobuf-25.1/csharp/src/Google.Protobuf/",
            "protobuf-25.1/csharp/keys/", "protobuf-25.1/LICENSE"))), filter="data")
    root = work / "protobuf-25.1"
    src = root / "csharp/src/Google.Protobuf"
    patch_sources(src)
    project = src / "Google.Protobuf.csproj"
    # Preserve the upstream version and strong name. No NuGet dependencies.
    project.write_text("""<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <TargetFramework>netstandard2.1</TargetFramework>
    <Version>3.25.1</Version>
    <InformationalVersion>3.25.1+gamepush</InformationalVersion>
    <LangVersion>10.0</LangVersion>
    <SignAssembly>true</SignAssembly>
    <AssemblyOriginatorKeyFile>../../keys/Google.Protobuf.snk</AssemblyOriginatorKeyFile>
    <DefineConstants>$(DefineConstants);GOOGLE_PROTOBUF_SUPPORT_FAST_STRING</DefineConstants>
    <AllowUnsafeBlocks>true</AllowUnsafeBlocks>
    <DebugType>none</DebugType>
    <PathMap>$(MSBuildProjectDirectory)=/Google.Protobuf</PathMap>
  </PropertyGroup>
</Project>
""", encoding="utf-8")
    subprocess.run(["dotnet", "build", project, "-c", "Release", "-p:NuGetAudit=false"], check=True)
    dll = src / "bin/Release/netstandard2.1/Google.Protobuf.dll"
    if b"System.Runtime.CompilerServices.Unsafe" in dll.read_bytes():
        raise ValueError("Unexpected Unsafe dependency")
    OUT.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(dll, OUT / dll.name)
    shutil.copyfile(root / "LICENSE", OUT / "Google.Protobuf.LICENSE.txt")
    print(OUT / dll.name)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        if len(sys.argv) > 1:
            archive = Path(sys.argv[1])
        else:
            archive = work / "v25.1.tar.gz"
            urllib.request.urlretrieve(URL, archive)
        build(work, archive)
