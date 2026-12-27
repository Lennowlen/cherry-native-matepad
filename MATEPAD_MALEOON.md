# Cherry Native MatePad 12 X

Target device: Huawei MatePad 12 X LRT-W09, Kirin T92B, Maleoon 920A, HarmonyOS API 31.

This branch adds a `matepad` build flavor. It maps to Cherry's Mali Switch 1 replay path, keeps the Android 12/API 31 minimum, disables frame generation by default, and builds on GitHub Actions.

The GPU driver is not replaced. The APK uses the tablet's native Huawei Vulkan driver. Compatibility must be validated on the actual device with the app readiness check and a legally dumped game.
