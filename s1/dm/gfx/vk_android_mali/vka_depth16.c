// 16-bit depth textures kept as D24 or D32F images (vka_tex.c d16_format): their texels converted on the way in and out, with the game's own bytes left as they are.
// Huawei's Maleoon advertises D16 and rejects its image views, and D32F left BOTW's scenes dark there (BOTWRecompAndroid #301, #516, whose choice of D24 and bias
// scale this follows; the conversion is our own). DM_VK_DEPTH16 (restart): 0 D16, 1 D32F, 2 D24; default: D24 on Maleoon, D16 on every other GPU
#if defined(__ANDROID__)
#include "vka.h"
#include "vka_depth16_spv.h"

typedef struct { uint64_t half, wide; uint32_t off, hrow, hslice, wrow, wslice, w, h, mode; } d16_pc;
static VkPipelineLayout g_lay; static VkPipeline g_pipe; static int g_st;   // g_st: 0 not tried, 1 made, -1 failed
static pthread_mutex_t g_mu = PTHREAD_MUTEX_INITIALIZER;

int vka_d16_ready(void) {
    pthread_mutex_lock(&g_mu);
    if (!g_st) {
        VkShaderModule sm = VK_NULL_HANDLE; VkResult r = VK_ERROR_FEATURE_NOT_PRESENT;
        VkPushConstantRange pr = {VK_SHADER_STAGE_COMPUTE_BIT, 0, sizeof(d16_pc)};
        VkPipelineLayoutCreateInfo li = {VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO, .pushConstantRangeCount = 1, .pPushConstantRanges = &pr};
        VkShaderModuleCreateInfo mi = {VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO, .codeSize = sizeof vka_depth16_spv, .pCode = vka_depth16_spv};
        if (V.bda && V.scr_bda) r = vk.vkCreatePipelineLayout(V.dev, &li, NULL, &g_lay);
        if (!r) r = vk.vkCreateShaderModule(V.dev, &mi, NULL, &sm);
        if (!r) {
            VkComputePipelineCreateInfo ci = {VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO, .layout = g_lay,
                .stage = {VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, .stage = VK_SHADER_STAGE_COMPUTE_BIT, .module = sm, .pName = "main"}};
            r = vk.vkCreateComputePipelines(V.dev, VK_NULL_HANDLE, 1, &ci, NULL, &g_pipe);
        }
        if (sm) vk.vkDestroyShaderModule(V.dev, sm, NULL);
        g_st = r || !g_pipe ? -1 : 1;
        if (g_st < 0) VRED("16-bit depth: no texel conversion on this device (%d): kept as D16", r);
    }
    int ok = g_st > 0;
    pthread_mutex_unlock(&g_mu);
    return ok;
}
static uint64_t addr_of(VkBuffer b) { VkBufferDeviceAddressInfo ai = {VK_STRUCTURE_TYPE_BUFFER_DEVICE_ADDRESS_INFO, .buffer = b}; return vk.vkGetBufferDeviceAddress(V.dev, &ai); }

// One region between the guest's 16-bit texels in buf and the image, through 32-bit texels in scratch memory
static void convert(VkCommandBuffer cb, VkBuffer buf, vka_img *im, const VkBufferImageCopy *r, int out) {
    uint32_t w = r->imageExtent.width, h = r->imageExtent.height, z = r->imageExtent.depth * r->imageSubresource.layerCount;
    if (!w || !h || !z) return;
    vka_span s;
    if (!vka_scratch((VkDeviceSize)w * h * z * 4, 16, &s)) { VRED_ONCE("16-bit depth: no scratch memory for a %ux%u copy: not done", w, h); return; }
    uint64_t half = addr_of(buf), wide = addr_of(s.buf);
    if (!half || !wide) { VRED_ONCE("16-bit depth: a buffer without an address: copy not done"); return; }
    half += r->bufferOffset; wide += s.off;
    uint32_t hrow = r->bufferRowLength ? r->bufferRowLength : w, hh = r->bufferImageHeight ? r->bufferImageHeight : h;
    d16_pc pc = {half & ~3ull, wide, (uint32_t)(half & 3) / 2, hrow, hrow * hh, w, w * h, w, h, (out ? 1u : 0u) | (im->f.vk == VK_FORMAT_D32_SFLOAT ? 2u : 0u)};
    VkBufferImageCopy c = *r; c.bufferOffset = s.off; c.bufferRowLength = 0; c.bufferImageHeight = 0;
    if (out) vk.vkCmdCopyImageToBuffer(cb, im->img, VK_IMAGE_LAYOUT_GENERAL, s.buf, 1, &c);
    vka_barrier(cb);
    vk.vkCmdBindPipeline(cb, VK_PIPELINE_BIND_POINT_COMPUTE, g_pipe);
    vk.vkCmdPushConstants(cb, g_lay, VK_SHADER_STAGE_COMPUTE_BIT, 0, sizeof pc, &pc);
    vk.vkCmdDispatch(cb, (w + 7) / 8, (h + 7) / 8, z);
    vka_barrier(cb);
    if (!out) vk.vkCmdCopyBufferToImage(cb, s.buf, im->img, VK_IMAGE_LAYOUT_GENERAL, 1, &c);
    if (cb == vka_rp_cb()) vka_dyn_invalidate();   // another compute pipeline and push constants than the game's
}
void vka_b2i(VkCommandBuffer cb, VkBuffer buf, vka_img *im, uint32_t n, const VkBufferImageCopy *r) {
    if (!vka_d16_wide(&im->f)) { vk.vkCmdCopyBufferToImage(cb, buf, im->img, VK_IMAGE_LAYOUT_GENERAL, n, r); return; }
    for (uint32_t i = 0; i < n; i++) convert(cb, buf, im, &r[i], 0);
}
void vka_i2b(VkCommandBuffer cb, vka_img *im, VkBuffer buf, uint32_t n, const VkBufferImageCopy *r) {
    if (!vka_d16_wide(&im->f)) { vk.vkCmdCopyImageToBuffer(cb, im->img, VK_IMAGE_LAYOUT_GENERAL, buf, n, r); return; }
    for (uint32_t i = 0; i < n; i++) convert(cb, buf, im, &r[i], 1);
}
#endif