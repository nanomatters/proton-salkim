#include <stdarg.h>
#include <stddef.h>

#include "windef.h"
#include "winbase.h"

#define COBJMACROS
#include "d3d11_4.h"
#include "dxvk-interop.h"
#include "vkd3d-proton-interop.h"
#include "vrclient_private.h"

WINE_DEFAULT_DEBUG_CHANNEL(vrclient);

struct set_overlay_texture_state
{
    w_Texture_t texture;
    w_VRVulkanTextureData_t vkdata;

    VkImageLayout image_layout;
    VkImageSubresourceRange subresources;
    IDXGIVkInteropSurface *dxvk_surface;
    IDXGIVkInteropDevice *dxvk_device;
    ID3D12DXVKInteropDevice *d3d12_device;
    ID3D12DXVKInteropDevice2 *d3d12_device2;
    ID3D12CommandQueue *d3d12_queue;
};

static void load_overlay_texture_dxvk( const w_Texture_t *texture, struct set_overlay_texture_state *state )
{
    VkImageCreateInfo image_info;
    IUnknown *texture_iface;

    TRACE( "texture = %p\n", texture );

    if (!(texture_iface = texture->handle))
    {
        WARN( "No D3D11 texture %p.\n", texture );
        return;
    }

    if (FAILED(texture_iface->lpVtbl->QueryInterface( texture_iface, &IID_IDXGIVkInteropSurface,
                                                      (void **)&state->dxvk_surface )))
    {
        WARN( "Invalid D3D11 texture %p.\n", texture );
        return;
    }

    state->texture = vrclient_translate_texture_dxvk( texture, &state->vkdata, state->dxvk_surface, &state->dxvk_device,
                                                      &state->image_layout, &image_info );
    state->subresources.aspectMask = VK_IMAGE_ASPECT_COLOR_BIT;
    state->subresources.baseMipLevel = 0;
    state->subresources.levelCount = image_info.mipLevels;
    state->subresources.baseArrayLayer = 0;
    state->subresources.layerCount = image_info.arrayLayers;

    state->dxvk_device->lpVtbl->TransitionSurfaceLayout( state->dxvk_device, state->dxvk_surface, &state->subresources,
                                                         state->image_layout, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL );
    state->dxvk_device->lpVtbl->FlushRenderingCommands( state->dxvk_device );
    state->dxvk_device->lpVtbl->LockSubmissionQueue( state->dxvk_device );
}

static void free_unix_overlay_texture_dxvk( struct set_overlay_texture_state *state )
{
    if (!state->dxvk_device) return;

    state->dxvk_device->lpVtbl->ReleaseSubmissionQueue( state->dxvk_device );
    state->dxvk_device->lpVtbl->TransitionSurfaceLayout( state->dxvk_device, state->dxvk_surface, &state->subresources,
                                                         VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, state->image_layout );
    state->dxvk_device->lpVtbl->Release( state->dxvk_device );
    state->dxvk_surface->lpVtbl->Release( state->dxvk_surface );
}

static struct compositor_data overlay_data;
static CRITICAL_SECTION overlay_cs = { NULL, -1, 0, 0, 0, 0 };

void free_overlay_data(void)
{
    EnterCriticalSection(&overlay_cs);
    free_compositor_data_d3d12_device(&overlay_data);
    LeaveCriticalSection(&overlay_cs);
}

static BOOL load_overlay_texture_d3d12( const w_Texture_t *texture, struct set_overlay_texture_state *state )
{
    HRESULT hr;
    VkImageCreateInfo image_info;
    ID3D12Resource *resource_iface;
    ID3D12CommandQueue *queue_iface;
    w_D3D12TextureData_t *texture_data = texture->handle;

    TRACE( "texture = %p\n", texture );

    if (!texture_data || !(resource_iface = texture_data->m_pResource) || !(queue_iface = texture_data->m_pCommandQueue))
    {
        WARN( "Invalid D3D12 texture %p.\n", texture );
        return FALSE;
    }

    hr = queue_iface->lpVtbl->GetDevice( queue_iface, &IID_ID3D12DXVKInteropDevice2, (void **)&state->d3d12_device2 );
    if (SUCCEEDED(hr))
        state->d3d12_device = (ID3D12DXVKInteropDevice *)state->d3d12_device2;
    else
        hr = queue_iface->lpVtbl->GetDevice( queue_iface, &IID_ID3D12DXVKInteropDevice, (void **)&state->d3d12_device );
    if (FAILED(hr))
    {
        WARN( "Failed to get vkd3d-proton device.\n" );
        return FALSE;
    }

    state->texture = vrclient_translate_texture_d3d12( texture, &state->vkdata, state->d3d12_device, resource_iface,
                                                      queue_iface, &state->image_layout, &image_info );
    if (state->texture.eType != TextureType_Vulkan) goto failed;

    state->d3d12_queue = queue_iface;
    state->subresources.aspectMask = VK_IMAGE_ASPECT_COLOR_BIT;
    state->subresources.baseMipLevel = 0;
    state->subresources.levelCount = image_info.mipLevels;
    state->subresources.baseArrayLayer = 0;
    state->subresources.layerCount = image_info.arrayLayers;

    /* An overlay may use a different device or queue than the compositor. */
    EnterCriticalSection(&overlay_cs);
    if (!compositor_data_set_d3d12_device( &overlay_data, state->d3d12_device, state->d3d12_device2,
                                           queue_iface, &state->vkdata )) goto failed_unlock;
    if (FAILED(state->d3d12_device->lpVtbl->LockCommandQueue( state->d3d12_device, queue_iface ))) goto failed_unlock;
    if (transition_image_layout(&overlay_data, (VkImage)state->vkdata.m_nImage, &state->subresources,
                                state->image_layout, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL))
        return TRUE;

    state->d3d12_device->lpVtbl->UnlockCommandQueue( state->d3d12_device, queue_iface );
failed_unlock:
    LeaveCriticalSection(&overlay_cs);
failed:
    IUnknown_Release(state->d3d12_device);
    state->d3d12_device = NULL;
    return FALSE;
}

static BOOL free_unix_overlay_texture_d3d12( struct set_overlay_texture_state *state )
{
    BOOL ret;

    if (!state->d3d12_device) return TRUE;

    ret = transition_image_layout(&overlay_data, (VkImage)state->vkdata.m_nImage, &state->subresources,
                            VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, state->image_layout);
    state->d3d12_device->lpVtbl->UnlockCommandQueue( state->d3d12_device, state->d3d12_queue );
    IUnknown_Release(state->d3d12_device);
    LeaveCriticalSection(&overlay_cs);
    return ret;
}

static BOOL load_overlay_texture( const w_Texture_t *texture, struct set_overlay_texture_state *state )
{
    switch (texture->eType)
    {
    case TextureType_DirectX:
        load_overlay_texture_dxvk( texture, state );
        break;
    case TextureType_DirectX12:
        return load_overlay_texture_d3d12( texture, state );
    }
    return TRUE;
}

static BOOL free_unix_overlay_texture( uint32_t type, struct set_overlay_texture_state *state )
{
    if (type == TextureType_DirectX) free_unix_overlay_texture_dxvk( state );
    else if (type == TextureType_DirectX12) return free_unix_overlay_texture_d3d12( state );
    return TRUE;
}

uint32_t __thiscall winIVROverlay_IVROverlay_001_SetOverlayTexture( struct w_iface *_this,
                                                                    uint64_t ulOverlayHandle, void *pTexture )
{
    FIXME( "unimplemented!\n" );
    return VROverlayError_InvalidHandle;
}

uint32_t __thiscall winIVROverlay_IVROverlay_002_SetOverlayTexture( struct w_iface *_this, uint64_t ulOverlayHandle,
                                                                    uint32_t eTextureType, void *pTexture )
{
    FIXME( "unimplemented!\n" );
    return VROverlayError_InvalidHandle;
}

uint32_t __thiscall winIVROverlay_IVROverlay_003_SetOverlayTexture( struct w_iface *_this, uint64_t ulOverlayHandle,
                                                                    uint32_t eTextureType, void *pTexture )
{
    FIXME( "unimplemented!\n" );
    return VROverlayError_InvalidHandle;
}

uint32_t __thiscall winIVROverlay_IVROverlay_004_SetOverlayTexture( struct w_iface *_this, uint64_t ulOverlayHandle,
                                                                    uint32_t eTextureType, void *pTexture )
{
    FIXME( "unimplemented!\n" );
    return VROverlayError_InvalidHandle;
}

uint32_t __thiscall winIVROverlay_IVROverlay_005_SetOverlayTexture( struct w_iface *_this, uint64_t ulOverlayHandle,
                                                                    uint32_t eTextureType, void *pTexture )
{
    FIXME( "unimplemented!\n" );
    return VROverlayError_InvalidHandle;
}

uint32_t __thiscall winIVROverlay_IVROverlay_006_SetOverlayTexture( struct w_iface *_this, uint64_t ulOverlayHandle,
                                                                    uint32_t eTextureType, void *pTexture )
{
    w_Texture_t texture =
    {
        .handle = pTexture,
        .eType = eTextureType,
    };
    struct set_overlay_texture_state state = { .texture = texture };
    struct IVROverlay_IVROverlay_006_SetOverlayTexture_params params =
    {
        .u_iface = _this->u_iface,
        .ulOverlayHandle = ulOverlayHandle,
    };

    TRACE( "%p %#I64x %d %p.\n", _this, ulOverlayHandle, eTextureType, pTexture );

    if (!load_overlay_texture( &texture, &state )) return VROverlayError_InvalidTexture;
    params.eTextureType = state.texture.eType;
    params.pTexture = state.texture.handle;
    VRCLIENT_CALL( IVROverlay_IVROverlay_006_SetOverlayTexture, &params );
    if (!free_unix_overlay_texture( eTextureType, &state )) return VROverlayError_InvalidTexture;

    return params._ret;
}

uint32_t __thiscall winIVROverlay_IVROverlay_007_SetOverlayTexture( struct w_iface *_this, uint64_t ulOverlayHandle,
                                                                    const w_Texture_t *pTexture )
{
    struct set_overlay_texture_state state = {.texture = *pTexture};
    struct IVROverlay_IVROverlay_007_SetOverlayTexture_params params =
    {
        .u_iface = _this->u_iface,
        .ulOverlayHandle = ulOverlayHandle,
        .pTexture = &state.texture,
    };

    TRACE( "%p\n", _this );

    if (!load_overlay_texture( pTexture, &state )) return VROverlayError_InvalidTexture;
    VRCLIENT_CALL( IVROverlay_IVROverlay_007_SetOverlayTexture, &params );
    if (!free_unix_overlay_texture( pTexture->eType, &state )) return VROverlayError_InvalidTexture;

    return params._ret;
}

uint32_t __thiscall winIVROverlay_IVROverlay_008_SetOverlayTexture( struct w_iface *_this, uint64_t ulOverlayHandle,
                                                                    const w_Texture_t *pTexture )
{
    struct set_overlay_texture_state state = {.texture = *pTexture};
    struct IVROverlay_IVROverlay_008_SetOverlayTexture_params params =
    {
        .u_iface = _this->u_iface,
        .ulOverlayHandle = ulOverlayHandle,
        .pTexture = &state.texture,
    };

    TRACE( "%p\n", _this );

    if (!load_overlay_texture( pTexture, &state )) return VROverlayError_InvalidTexture;
    VRCLIENT_CALL( IVROverlay_IVROverlay_008_SetOverlayTexture, &params );
    if (!free_unix_overlay_texture( pTexture->eType, &state )) return VROverlayError_InvalidTexture;

    return params._ret;
}

uint32_t __thiscall winIVROverlay_IVROverlay_010_SetOverlayTexture( struct w_iface *_this, uint64_t ulOverlayHandle,
                                                                    const w_Texture_t *pTexture )
{
    struct set_overlay_texture_state state = {.texture = *pTexture};
    struct IVROverlay_IVROverlay_010_SetOverlayTexture_params params =
    {
        .u_iface = _this->u_iface,
        .ulOverlayHandle = ulOverlayHandle,
        .pTexture = &state.texture,
    };

    TRACE( "%p\n", _this );

    if (!load_overlay_texture( pTexture, &state )) return VROverlayError_InvalidTexture;
    VRCLIENT_CALL( IVROverlay_IVROverlay_010_SetOverlayTexture, &params );
    if (!free_unix_overlay_texture( pTexture->eType, &state )) return VROverlayError_InvalidTexture;

    return params._ret;
}

uint32_t __thiscall winIVROverlay_IVROverlay_011_SetOverlayTexture( struct w_iface *_this, uint64_t ulOverlayHandle,
                                                                    const w_Texture_t *pTexture )
{
    struct set_overlay_texture_state state = {.texture = *pTexture};
    struct IVROverlay_IVROverlay_011_SetOverlayTexture_params params =
    {
        .u_iface = _this->u_iface,
        .ulOverlayHandle = ulOverlayHandle,
        .pTexture = &state.texture,
    };

    TRACE( "%p\n", _this );

    if (!load_overlay_texture( pTexture, &state )) return VROverlayError_InvalidTexture;
    VRCLIENT_CALL( IVROverlay_IVROverlay_011_SetOverlayTexture, &params );
    if (!free_unix_overlay_texture( pTexture->eType, &state )) return VROverlayError_InvalidTexture;

    return params._ret;
}

uint32_t __thiscall winIVROverlay_IVROverlay_012_SetOverlayTexture( struct w_iface *_this, uint64_t ulOverlayHandle,
                                                                    const w_Texture_t *pTexture )
{
    struct set_overlay_texture_state state = {.texture = *pTexture};
    struct IVROverlay_IVROverlay_012_SetOverlayTexture_params params =
    {
        .u_iface = _this->u_iface,
        .ulOverlayHandle = ulOverlayHandle,
        .pTexture = &state.texture,
    };

    TRACE( "%p\n", _this );

    if (!load_overlay_texture( pTexture, &state )) return VROverlayError_InvalidTexture;
    VRCLIENT_CALL( IVROverlay_IVROverlay_012_SetOverlayTexture, &params );
    if (!free_unix_overlay_texture( pTexture->eType, &state )) return VROverlayError_InvalidTexture;

    return params._ret;
}

uint32_t __thiscall winIVROverlay_IVROverlay_013_SetOverlayTexture( struct w_iface *_this, uint64_t ulOverlayHandle,
                                                                    const w_Texture_t *pTexture )
{
    struct set_overlay_texture_state state = {.texture = *pTexture};
    struct IVROverlay_IVROverlay_013_SetOverlayTexture_params params =
    {
        .u_iface = _this->u_iface,
        .ulOverlayHandle = ulOverlayHandle,
        .pTexture = &state.texture,
    };

    TRACE( "%p\n", _this );

    if (!load_overlay_texture( pTexture, &state )) return VROverlayError_InvalidTexture;
    VRCLIENT_CALL( IVROverlay_IVROverlay_013_SetOverlayTexture, &params );
    if (!free_unix_overlay_texture( pTexture->eType, &state )) return VROverlayError_InvalidTexture;

    return params._ret;
}

uint32_t __thiscall winIVROverlay_IVROverlay_014_SetOverlayTexture( struct w_iface *_this, uint64_t ulOverlayHandle,
                                                                    const w_Texture_t *pTexture )
{
    struct set_overlay_texture_state state = {.texture = *pTexture};
    struct IVROverlay_IVROverlay_014_SetOverlayTexture_params params =
    {
        .u_iface = _this->u_iface,
        .ulOverlayHandle = ulOverlayHandle,
        .pTexture = &state.texture,
    };

    TRACE( "%p\n", _this );

    if (!load_overlay_texture( pTexture, &state )) return VROverlayError_InvalidTexture;
    VRCLIENT_CALL( IVROverlay_IVROverlay_014_SetOverlayTexture, &params );
    if (!free_unix_overlay_texture( pTexture->eType, &state )) return VROverlayError_InvalidTexture;

    return params._ret;
}

uint32_t __thiscall winIVROverlay_IVROverlay_016_SetOverlayTexture( struct w_iface *_this, uint64_t ulOverlayHandle,
                                                                    const w_Texture_t *pTexture )
{
    struct set_overlay_texture_state state = {.texture = *pTexture};
    struct IVROverlay_IVROverlay_016_SetOverlayTexture_params params =
    {
        .u_iface = _this->u_iface,
        .ulOverlayHandle = ulOverlayHandle,
        .pTexture = &state.texture,
    };

    TRACE( "%p\n", _this );

    if (!load_overlay_texture( pTexture, &state )) return VROverlayError_InvalidTexture;
    VRCLIENT_CALL( IVROverlay_IVROverlay_016_SetOverlayTexture, &params );
    if (!free_unix_overlay_texture( pTexture->eType, &state )) return VROverlayError_InvalidTexture;

    return params._ret;
}

uint32_t __thiscall winIVROverlay_IVROverlay_017_SetOverlayTexture( struct w_iface *_this, uint64_t ulOverlayHandle,
                                                                    const w_Texture_t *pTexture )
{
    struct set_overlay_texture_state state = {.texture = *pTexture};
    struct IVROverlay_IVROverlay_017_SetOverlayTexture_params params =
    {
        .u_iface = _this->u_iface,
        .ulOverlayHandle = ulOverlayHandle,
        .pTexture = &state.texture,
    };

    TRACE( "%p\n", _this );

    if (!load_overlay_texture( pTexture, &state )) return VROverlayError_InvalidTexture;
    VRCLIENT_CALL( IVROverlay_IVROverlay_017_SetOverlayTexture, &params );
    if (!free_unix_overlay_texture( pTexture->eType, &state )) return VROverlayError_InvalidTexture;

    return params._ret;
}

uint32_t __thiscall winIVROverlay_IVROverlay_018_SetOverlayTexture( struct w_iface *_this, uint64_t ulOverlayHandle,
                                                                    const w_Texture_t *pTexture )
{
    struct set_overlay_texture_state state = {.texture = *pTexture};
    struct IVROverlay_IVROverlay_018_SetOverlayTexture_params params =
    {
        .u_iface = _this->u_iface,
        .ulOverlayHandle = ulOverlayHandle,
        .pTexture = &state.texture,
    };

    TRACE( "%p\n", _this );

    if (!load_overlay_texture( pTexture, &state )) return VROverlayError_InvalidTexture;
    VRCLIENT_CALL( IVROverlay_IVROverlay_018_SetOverlayTexture, &params );
    if (!free_unix_overlay_texture( pTexture->eType, &state )) return VROverlayError_InvalidTexture;

    return params._ret;
}

uint32_t __thiscall winIVROverlay_IVROverlay_019_SetOverlayTexture( struct w_iface *_this, uint64_t ulOverlayHandle,
                                                                    const w_Texture_t *pTexture )
{
    struct set_overlay_texture_state state = {.texture = *pTexture};
    struct IVROverlay_IVROverlay_019_SetOverlayTexture_params params =
    {
        .u_iface = _this->u_iface,
        .ulOverlayHandle = ulOverlayHandle,
        .pTexture = &state.texture,
    };

    TRACE( "%p\n", _this );

    if (!load_overlay_texture( pTexture, &state )) return VROverlayError_InvalidTexture;
    VRCLIENT_CALL( IVROverlay_IVROverlay_019_SetOverlayTexture, &params );
    if (!free_unix_overlay_texture( pTexture->eType, &state )) return VROverlayError_InvalidTexture;

    return params._ret;
}

uint32_t __thiscall winIVROverlay_IVROverlay_020_SetOverlayTexture( struct w_iface *_this, uint64_t ulOverlayHandle,
                                                                    const w_Texture_t *pTexture )
{
    struct set_overlay_texture_state state = {.texture = *pTexture};
    struct IVROverlay_IVROverlay_020_SetOverlayTexture_params params =
    {
        .u_iface = _this->u_iface,
        .ulOverlayHandle = ulOverlayHandle,
        .pTexture = &state.texture,
    };

    TRACE( "%p\n", _this );

    if (!load_overlay_texture( pTexture, &state )) return VROverlayError_InvalidTexture;
    VRCLIENT_CALL( IVROverlay_IVROverlay_020_SetOverlayTexture, &params );
    if (!free_unix_overlay_texture( pTexture->eType, &state )) return VROverlayError_InvalidTexture;

    return params._ret;
}

uint32_t __thiscall winIVROverlay_IVROverlay_021_SetOverlayTexture( struct w_iface *_this, uint64_t ulOverlayHandle,
                                                                    const w_Texture_t *pTexture )
{
    struct set_overlay_texture_state state = {.texture = *pTexture};
    struct IVROverlay_IVROverlay_021_SetOverlayTexture_params params =
    {
        .u_iface = _this->u_iface,
        .ulOverlayHandle = ulOverlayHandle,
        .pTexture = &state.texture,
    };

    TRACE( "%p\n", _this );

    if (!load_overlay_texture( pTexture, &state )) return VROverlayError_InvalidTexture;
    VRCLIENT_CALL( IVROverlay_IVROverlay_021_SetOverlayTexture, &params );
    if (!free_unix_overlay_texture( pTexture->eType, &state )) return VROverlayError_InvalidTexture;

    return params._ret;
}

uint32_t __thiscall winIVROverlay_IVROverlay_022_SetOverlayTexture( struct w_iface *_this, uint64_t ulOverlayHandle,
                                                                    const w_Texture_t *pTexture )
{
    struct set_overlay_texture_state state = {.texture = *pTexture};
    struct IVROverlay_IVROverlay_022_SetOverlayTexture_params params =
    {
        .u_iface = _this->u_iface,
        .ulOverlayHandle = ulOverlayHandle,
        .pTexture = &state.texture,
    };

    TRACE( "%p\n", _this );

    if (!load_overlay_texture( pTexture, &state )) return VROverlayError_InvalidTexture;
    VRCLIENT_CALL( IVROverlay_IVROverlay_022_SetOverlayTexture, &params );
    if (!free_unix_overlay_texture( pTexture->eType, &state )) return VROverlayError_InvalidTexture;

    return params._ret;
}

uint32_t __thiscall winIVROverlay_IVROverlay_024_SetOverlayTexture( struct w_iface *_this, uint64_t ulOverlayHandle,
                                                                    const w_Texture_t *pTexture )
{
    struct set_overlay_texture_state state = {.texture = *pTexture};
    struct IVROverlay_IVROverlay_024_SetOverlayTexture_params params =
    {
        .u_iface = _this->u_iface,
        .ulOverlayHandle = ulOverlayHandle,
        .pTexture = &state.texture,
    };

    TRACE( "%p\n", _this );

    if (!load_overlay_texture( pTexture, &state )) return VROverlayError_InvalidTexture;
    VRCLIENT_CALL( IVROverlay_IVROverlay_024_SetOverlayTexture, &params );
    if (!free_unix_overlay_texture( pTexture->eType, &state )) return VROverlayError_InvalidTexture;

    return params._ret;
}

uint32_t __thiscall winIVROverlay_IVROverlay_025_SetOverlayTexture( struct w_iface *_this, uint64_t ulOverlayHandle,
                                                                    const w_Texture_t *pTexture )
{
    struct set_overlay_texture_state state = {.texture = *pTexture};
    struct IVROverlay_IVROverlay_025_SetOverlayTexture_params params =
    {
        .u_iface = _this->u_iface,
        .ulOverlayHandle = ulOverlayHandle,
        .pTexture = &state.texture,
    };

    TRACE( "%p\n", _this );

    if (!load_overlay_texture( pTexture, &state )) return VROverlayError_InvalidTexture;
    VRCLIENT_CALL( IVROverlay_IVROverlay_025_SetOverlayTexture, &params );
    if (!free_unix_overlay_texture( pTexture->eType, &state )) return VROverlayError_InvalidTexture;

    return params._ret;
}

uint32_t __thiscall winIVROverlay_IVROverlay_026_SetOverlayTexture( struct w_iface *_this, uint64_t ulOverlayHandle,
                                                                    const w_Texture_t *pTexture )
{
    struct set_overlay_texture_state state = {.texture = *pTexture};
    struct IVROverlay_IVROverlay_026_SetOverlayTexture_params params =
    {
        .u_iface = _this->u_iface,
        .ulOverlayHandle = ulOverlayHandle,
        .pTexture = &state.texture,
    };

    TRACE( "%p\n", _this );

    if (!load_overlay_texture( pTexture, &state )) return VROverlayError_InvalidTexture;
    VRCLIENT_CALL( IVROverlay_IVROverlay_026_SetOverlayTexture, &params );
    if (!free_unix_overlay_texture( pTexture->eType, &state )) return VROverlayError_InvalidTexture;

    return params._ret;
}

uint32_t __thiscall winIVROverlay_IVROverlay_027_SetOverlayTexture( struct w_iface *_this, uint64_t ulOverlayHandle,
                                                                    const w_Texture_t *pTexture )
{
    struct set_overlay_texture_state state = {.texture = *pTexture};
    struct IVROverlay_IVROverlay_027_SetOverlayTexture_params params =
    {
        .u_iface = _this->u_iface,
        .ulOverlayHandle = ulOverlayHandle,
        .pTexture = &state.texture,
    };

    TRACE( "%p\n", _this );

    if (!load_overlay_texture( pTexture, &state )) return VROverlayError_InvalidTexture;
    VRCLIENT_CALL( IVROverlay_IVROverlay_027_SetOverlayTexture, &params );
    if (!free_unix_overlay_texture( pTexture->eType, &state )) return VROverlayError_InvalidTexture;

    return params._ret;
}

uint32_t __thiscall winIVROverlay_IVROverlay_028_SetOverlayTexture( struct w_iface *_this, uint64_t ulOverlayHandle,
                                                                    const w_Texture_t *pTexture )
{
    struct set_overlay_texture_state state = {.texture = *pTexture};
    struct IVROverlay_IVROverlay_028_SetOverlayTexture_params params =
    {
        .u_iface = _this->u_iface,
        .ulOverlayHandle = ulOverlayHandle,
        .pTexture = &state.texture,
    };

    TRACE( "%p\n", _this );

    if (!load_overlay_texture( pTexture, &state )) return VROverlayError_InvalidTexture;
    VRCLIENT_CALL( IVROverlay_IVROverlay_028_SetOverlayTexture, &params );
    if (!free_unix_overlay_texture( pTexture->eType, &state )) return VROverlayError_InvalidTexture;

    return params._ret;
}

uint32_t __thiscall winIVROverlay_IVROverlay_029_SetOverlayTexture( struct w_iface *_this, uint64_t ulOverlayHandle,
                                                                    const w_Texture_t *pTexture )
{
    struct set_overlay_texture_state state = {.texture = *pTexture};
    struct IVROverlay_IVROverlay_029_SetOverlayTexture_params params =
    {
        .u_iface = _this->u_iface,
        .ulOverlayHandle = ulOverlayHandle,
        .pTexture = &state.texture,
    };

    TRACE( "%p\n", _this );

    if (!load_overlay_texture( pTexture, &state )) return VROverlayError_InvalidTexture;
    VRCLIENT_CALL( IVROverlay_IVROverlay_029_SetOverlayTexture, &params );
    if (!free_unix_overlay_texture( pTexture->eType, &state )) return VROverlayError_InvalidTexture;

    return params._ret;
}
