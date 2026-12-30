#!/usr/bin/env python3
"""A3#12 host reproduction and A3#6 audit for sinjoh S3 (Wi-Fi stub exit class).

Compiles the generated WVR stand-ins from tools/game/make_game_wifi_stubs.py
against the shipping WirelessDriver_Init extracted verbatim from
build/upstream/src/unk_02033200.c. On the pre-fix tree the stub returns 0
(WVR_RESULT_SUCCESS), so WirelessDriver_Init takes OS_Terminate and the app
exits to HOME; after the fix the stub returns WVR_RESULT_DISABLE, the caller
checks that value and shows the game's own error screen instead.

The audit part checks every generated WVR_ stand-in against its checked SDK
result and fails if a new OS_Terminate exit site appears in game code.

Run with: python3 tests/native/test_wifi_stubs.py
"""

from __future__ import annotations

import importlib.util
import pathlib
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
GEN = ROOT / "tools/game/make_game_wifi_stubs.py"
WVR_COMMON = ROOT / "build/NitroSDK/include/nitro/wvr/common/wvr_common.h"
WIRELESS_C = ROOT / "build/upstream/src/unk_02033200.c"
UPSTREAM_SRC = ROOT / "build/upstream/src"

HARNESS_HEAD = r"""
#include <stdio.h>
#include <stddef.h>
#define WVR_RESULT_SUCCESS 0
#define WVR_RESULT_OPERATING 1
#define WVR_RESULT_DISABLE 2
#define GX_VRAM_ARM7_128_D 3
#define WIRELESS_DRIVER_STATUS_CONNECTED 1
#define WIRELESS_DRIVER_STATUS_CONNECTING 2
static int s_logged, s_terminated, s_error_screen;
static int sWirelessDriverStatus;
int WVR_StartUpAsync(int vram, void *cb, void *arg);
void WVR_TerminateAsync(void *cb, void *arg);
int NitroPort_Unimplemented(const char *name) { (void)name; ++s_logged; return 0; }
void OS_Terminate(void) { ++s_terminated; }
void ErrorMessageReset_PrintErrorAndReset(void) { ++s_error_screen; }
void SleepLock(int id) { (void)id; }
static void WirelessDriver_InitCallback(void *arg, int result) { (void)arg; (void)result; }
"""

HARNESS_TAIL = r"""
int main(void) {
    printf("wvr_startup=%d ", WVR_StartUpAsync(GX_VRAM_ARM7_128_D, NULL, NULL));
    WirelessDriver_Init();
    printf("stub_logs=%d terminated=%d error_screen=%d status=%d\n",
           s_logged, s_terminated, s_error_screen, sWirelessDriverStatus);
    return (s_terminated == 0 && s_error_screen == 1 && sWirelessDriverStatus == 2) ? 0 : 1;
}
"""


def load_generator():
    spec = importlib.util.spec_from_file_location("make_game_wifi_stubs", GEN)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def extract_function(text: str, signature: str) -> str:
    start = text.index(signature)
    brace = text.index("{", start)
    depth = 0
    for i in range(brace, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[start : i + 1]
    raise RuntimeError("unbalanced braces in " + signature)


def sdk_wvr_disable() -> int:
    """Read WVR_RESULT_DISABLE from the pinned SDK header, never guess it."""
    text = WVR_COMMON.read_text(encoding="utf-8")
    match = re.search(r"\bWVR_RESULT_SUCCESS\s*=\s*(\d+)", text)
    assert match, "WVR_RESULT_SUCCESS missing from " + str(WVR_COMMON)
    value = int(match.group(1))
    started = False
    for line in text.splitlines():
        if "WVR_RESULT_SUCCESS" in line and "=" in line:
            started = True
            continue
        if not started:
            continue
        match2 = re.search(r"^\s*(WVR_RESULT_\w+)", line)
        if match2:
            value += 1
            if match2.group(1) == "WVR_RESULT_DISABLE":
                return value
    raise AssertionError("WVR_RESULT_DISABLE missing from " + str(WVR_COMMON))


class WifiStubExit(unittest.TestCase):
    def test_wvr_disable_path_shows_in_game_error(self):
        self.assertTrue(WIRELESS_C.is_file(), "run python3 tools/game/bootstrap.py first")
        gen = load_generator()
        disable = sdk_wvr_disable()
        self.assertEqual(disable, 2)
        names = ["WVR_StartUpAsync", "WVR_TerminateAsync"]
        stub = gen.render(names, set()).replace(
            "#include <nitro_port.h>", "int NitroPort_Unimplemented(const char *name);"
        )
        init = extract_function(WIRELESS_C.read_text(encoding="utf-8"), "void WirelessDriver_Init(void)")
        self.assertIn("WVR_RESULT_DISABLE == WVR_StartUpAsync", init)
        self.assertIn("ErrorMessageReset_PrintErrorAndReset();", init)

        cc = shutil.which("gcc") or "cc"
        (pathlib.Path.home() / "scratch").mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="sinjoh-s3-", dir=pathlib.Path.home() / "scratch") as tmp:
            base = pathlib.Path(tmp)
            (base / "stub.c").write_text(stub, encoding="utf-8")
            (base / "harness.c").write_text(HARNESS_HEAD + init + HARNESS_TAIL, encoding="utf-8")
            exe = base / "harness"
            build = subprocess.run(
                [cc, "-std=gnu11", "-O2", "-Wall", "-Wextra", "-DSDK_PORT_3DS", "-o", str(exe),
                 str(base / "harness.c"), str(base / "stub.c")],
                capture_output=True, text=True,
            )
            self.assertEqual(build.returncode, 0, build.stdout + build.stderr)
            run = subprocess.run([str(exe)], capture_output=True, text=True)
            print(run.stdout, end="")
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            self.assertIn(f"wvr_startup={disable} ", run.stdout)
            self.assertIn("stub_logs=2 terminated=0 error_screen=1 status=2", run.stdout)

    def test_no_generated_wvr_stub_returns_success(self):
        gen = load_generator()
        disable = sdk_wvr_disable()
        names = ["WVR_StartUpAsync", "WVR_TerminateAsync", "DWC_Init", "PPW_LobbyGetLastError"]
        text = gen.render(names, set())
        self.assertIn(f"#define WVR_RESULT_DISABLE {disable}", text)
        for name in names:
            line = next(l for l in text.splitlines() if l.startswith(f"int {name}(void)"))
            expected = "WirelessOff" if name.startswith("WVR_") else "Unavailable"
            self.assertIn(f"return {expected}(", line, name)
        self.assertIn(f"return WVR_RESULT_DISABLE;", text)

    def test_no_active_os_terminate_in_game_code(self):
        """A3#6: new OS_Terminate exit sites in game code must not go unnoticed."""
        active = []
        for path in sorted(UPSTREAM_SRC.rglob("*.c")):
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
            # Track whether the current line sits in the #else of an
            # SDK_PORT_3DS guard; the 3DS build compiles only the #ifdef arm.
            stack: list[str] = []
            in_comment = False
            for i, line in enumerate(lines):
                stripped = line.strip()
                if stripped.startswith("#ifdef SDK_PORT_3DS"):
                    stack.append("port")
                    continue
                if stripped.startswith("#if"):
                    stack.append("other")
                    continue
                if stripped.startswith("#else"):
                    if stack:
                        stack[-1] = "else"
                    continue
                if stripped.startswith("#endif"):
                    if stack:
                        stack.pop()
                    continue
                if "/*" in stripped and "*/" not in stripped:
                    in_comment = True
                    continue
                if in_comment:
                    if "*/" in stripped:
                        in_comment = False
                    continue
                if "OS_Terminate()" not in stripped or stripped.startswith("//"):
                    continue
                if "else" in stack:
                    continue
                active.append(f"{path.relative_to(UPSTREAM_SRC)}:{i + 1}: {stripped}")
        print(f"OS_Terminate sites active under SDK_PORT_3DS: {len(active)}")
        self.assertEqual(active, [], "\n".join(active))


if __name__ == "__main__":
    unittest.main()
