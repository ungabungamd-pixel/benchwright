"""Machine detection on AMD: the GPU memory an APU can really use, and the llama.cpp backend Lemonade says this
machine supports."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from benchwright import config as C

GiB = 2 ** 30


def info(processor="AMD Ryzen 7 7800X3D", rocm="unsupported", vulkan="installed", cuda="unsupported", gpus=None):
    return {"Processor": processor, "devices": {"amd_gpu": gpus or []},
            "recipes": {"llamacpp": {"backends": {"cuda": {"state": cuda}, "rocm": {"state": rocm},
                                                  "vulkan": {"state": vulkan}, "cpu": {"state": "installable"}}}}}


class StrixHaloMemory(unittest.TestCase):
    def sysfs(self, vram, gtt):
        root = Path(tempfile.mkdtemp())
        dev = root / "card1" / "device"
        dev.mkdir(parents=True)
        (dev / "mem_info_vram_total").write_text(str(vram))
        (dev / "mem_info_gtt_total").write_text(str(gtt))
        return root

    def test_the_gtt_limit_not_three_quarters_of_ram(self):
        """A stock 128 GB box: 512 MB carve-out, the GTT limit at half the RAM. Auto must not pick gpu-96gb."""
        root = self.sysfs(512 * 2 ** 20, 64 * GiB)
        self.assertEqual(C._amdgpu_sysfs_gb(root), 64.0)
        with mock.patch("shutil.which", return_value=None), \
                mock.patch.object(C, "lemonade_system_info", return_value=info("AMD RYZEN AI MAX+ 395")), \
                mock.patch.object(C, "_amdgpu_sysfs_gb", return_value=64.0), \
                mock.patch.object(C, "_is_apu", return_value=True):
            gb, how = C.detect_vram_gb()
            self.assertEqual(gb, 64.0)
            self.assertIn("GTT", how)
            self.assertEqual(C.auto_profile()[0], "gpu-64gb")

    def test_a_raised_limit_or_a_carve_out_counts(self):
        self.assertEqual(C._amdgpu_sysfs_gb(self.sysfs(96 * GiB, 16 * GiB)), 96.0)     # BIOS carve-out of 96 GB
        self.assertEqual(C._amdgpu_sysfs_gb(self.sysfs(512 * 2 ** 20, 110 * GiB)), 110.0)   # raised with amd-ttm

    def test_windows_uses_lemonades_report(self):
        i = info("AMD RYZEN AI MAX+ 395", gpus=[{"available": True, "integrated": True, "vram_gb": 0.5,
                                                 "virtual_mem_gb": 63.8}])
        with mock.patch("shutil.which", return_value=None), \
                mock.patch.object(C, "lemonade_system_info", return_value=i), \
                mock.patch.object(C, "_amdgpu_sysfs_gb", return_value=0.0):
            gb, how = C.detect_vram_gb()
        self.assertEqual(gb, 63.8)
        self.assertIn("Lemonade", how)


class Backend(unittest.TestCase):
    def prof(self):
        return C.Profile(name="t", base="http://localhost:13305", api_key_env="X", memory_budget_gb=0,
                         max_loaded_models=1, router_name="r", llamacpp_backend="auto", ctx_size=None, roles={},
                         path=Path("."), vram_gb=0, tested="", amd={})

    def test_rocm_tools_on_an_unsupported_card_give_vulkan(self):
        """An RX 5700 XT with rocm-smi installed: Lemonade says ROCm is unsupported, so Vulkan."""
        with mock.patch("shutil.which", side_effect=lambda t: "/usr/bin/" + t if t in ("rocm-smi", "hipinfo") else None):
            self.assertEqual(C.resolve_backend(self.prof(), info(rocm="unsupported")), "vulkan")

    def test_rocm_when_lemonade_supports_it(self):
        self.assertEqual(C.resolve_backend(self.prof(), info(rocm="installable")), "rocm")

    def test_cuda_first_when_supported(self):
        self.assertEqual(C.resolve_backend(self.prof(), info(cuda="installed")), "cuda")

    def test_without_lemonade_amd_gets_vulkan(self):
        with mock.patch.object(C, "lemonade_system_info", return_value=None), \
                mock.patch("shutil.which", side_effect=lambda t: "/usr/bin/" + t if t == "rocm-smi" else None):
            self.assertEqual(C.resolve_backend(self.prof()), "vulkan")

    def test_the_profiles_own_backend_wins(self):
        p = self.prof()
        p.llamacpp_backend = "rocm"
        self.assertEqual(C.resolve_backend(p, info(rocm="unsupported")), "rocm")


if __name__ == "__main__":
    unittest.main()
