"""Package the verified firmware and recorder with exact input hashes."""
from pathlib import Path
import hashlib
import json
import shutil
import zipfile

HERE = Path(__file__).resolve().parent
KIT = HERE / "contributor-kit"
BOARD = Path.home() / "AppData/Local/Arduino15/packages/multi4in1/hardware/STM32F1/1.3.1"
COPIED = HERE.parent.parent / ".arduino-data/packages/multi4in1/hardware/STM32F1/1.3.1"
if not BOARD.exists():
    BOARD = COPIED


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def hashes(root):
    return {str(p.relative_to(root)).replace("\\", "/"): sha(p)
            for p in sorted(root.rglob("*")) if p.is_file()}


def main():
    source = HERE / "buildout/manual/Multiprotocol.ino.bin"
    data = source.read_bytes()
    assert len(data) <= 120808 and data[-24:] == b"multi-x00001b81-01030477"
    dest = KIT / "firmware/P51_CONFIGURABLE_AETR.bin"
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, dest)
    digest = sha(dest)
    (KIT / "firmware/configurable.json").write_text(json.dumps({
        "filename": dest.name, "sha256": digest, "bytes": len(data),
        "signature": "multi-x00001b81-01030477",
        "fqbn": "multi4in1:STM32F1:multistm32f103cb:debug_option=native",
        "channel_order": "AETR", "configuration": "EdgeTX RX00-08; option 0 logs, option 1 suppresses logs"
    }, indent=2) + "\n")
    tool = BOARD.parents[2] / "tools/xpack-arm-none-eabi-gcc/8.3.1-1.4/bin/arm-none-eabi-g++.exe"
    provenance = {
        "base_repo_commit": "d0cac2a917bc8f6701224fcd54adace32d86ba3b",
        "v13_upstream_commit": "0030585a",
        "preserved_v13_zip_sha256": "15e199627ffb666069fff00558599980e673f6db1bac58da54127889fab4bc7f",
        "board_package": "multi4in1 STM32F1 1.3.1",
        "compiler": "xPack ARM GCC 8.3.1-1.4",
        "build_command": "python p51-v13/build_manual.py <STM32F1-1.3.1-board-path>",
        "board_platform_sha256": sha(BOARD / "platform.txt"),
        "compiler_exe_sha256": sha(tool),
        "do_version_sha256": sha(BOARD / "tools/win/do_version.exe"),
        "source_files_sha256": hashes(HERE / "buildsrc/Multiprotocol"),
        "pinned_board_objects_sha256": hashes(HERE / "build-base"),
        "build_script_sha256": sha(HERE / "build_manual.py"),
        "amalgamated_cpp_sha256": sha(HERE / "buildout/manual/amalgamated.cpp"),
        "preprocessed_cpp_sha256": sha(HERE / "buildout/manual/preproc/ctags_target_for_gcc_minus_e.cpp"),
        "sketch_object_sha256": sha(HERE / "buildout/manual/sketch.o"),
        "elf_sha256": sha(HERE / "buildout/manual/firmware.elf"),
        "firmware_sha256": digest, "firmware_bytes": len(data),
        "hardware_validation": "not performed"
    }
    (KIT / "BUILD_PROVENANCE.json").write_text(json.dumps(provenance, indent=2) + "\n")
    files = [p for p in sorted(KIT.rglob("*")) if p.is_file() and "__pycache__" not in p.parts
             and p.name != "SHA256SUMS.txt"]
    checks = [f"{sha(p)}  {p.relative_to(KIT).as_posix()}" for p in files]
    (KIT / "SHA256SUMS.txt").write_text("\n".join(checks) + "\n")
    files.append(KIT / "SHA256SUMS.txt")
    archive = HERE / "P51-CONFIGURABLE-DIAGNOSTIC-KIT.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for p in files:
            z.write(p, "P51-Configurable-Diagnostic/" + p.relative_to(KIT).as_posix())
    print(f"{archive}: {sha(archive)}")


if __name__ == "__main__":
    main()
