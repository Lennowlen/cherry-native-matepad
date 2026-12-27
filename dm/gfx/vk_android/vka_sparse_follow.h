// What a refresh of a sparse pool's texture does with one of its levels (vka_tex.c upload_sparse_parts).
// A texture the CPU alone writes follows its storage: the bands whose mappings or pages changed are read from the page table again. Once the GPU has written into the image (a
// buffer to texture copy streaming a tile in, a draw), those texels are in the image only, never in the physical pages behind it. A band is one row of blocks across the whole
// level, so one tile mapped in it brought the stale storage back over every tile beside it: Mario Kart World's 8192x8192 atlases of 68 layers were sent whole from storage at
// each mapping change. Such an image takes from its storage only the levels it did not have before (a rebase to a finer level); of the others just the tile bindings follow
// Plain C, no Vulkan, for the unit test (dm/host/tests/t_android_sparsefollow.c)
#pragma once
#include <stdint.h>

enum { VKSF_BIND_CHANGED, VKSF_BIND_ALL, VKSF_UPLOAD_CHANGED, VKSF_UPLOAD_ALL };

// bind_only: a GPU-written residency image (sparse_bind). all: a whole upload (a new image), else what changed since the last. keep: texture levels from this one on were copied
// over from the image before (img_rebase; 0: none). follow: DM_VK_SPARSE_GPU_FOLLOW, 2 = the storage goes over the GPU's texels as in 350 to 353
static inline int vksf_level(int bind_only, int all, int gpu_owned, uint32_t keep, uint32_t level, int follow) {
    int kept = keep && level >= keep;
    if (bind_only) return all ? VKSF_BIND_ALL : VKSF_BIND_CHANGED;
    if (follow == 2 || !gpu_owned) return all && !kept ? VKSF_UPLOAD_ALL : VKSF_UPLOAD_CHANGED;
    if (kept) return VKSF_BIND_ALL;   // (the image is new: none of its tiles is bound yet)
    return all ? VKSF_UPLOAD_ALL : VKSF_BIND_CHANGED;
}
