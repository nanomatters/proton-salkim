#include <string>
#include <vector>
#include <sstream>
#include <algorithm>
#include <new>
#include <unordered_map>

#include "unix_private.h"

#include <winternl.h>
#include <dlfcn.h>
#include <pthread.h>
#include <stdlib.h>

#if 0
#pragma makedep unix
#endif

WINE_DEFAULT_DEBUG_CHANNEL(vrclient);

static void *(*p_HmdSystemFactory)( const char *name, int *return_code );
static void *(*p_VRClientCoreFactory)( const char *name, int *return_code );

static PFN_vkCreateInstance p_vkCreateInstance;
static PFN_vkDestroyInstance p_vkDestroyInstance;
static PFN_vkEnumeratePhysicalDevices p_vkEnumeratePhysicalDevices;
PFN_vkGetPhysicalDeviceProperties p_vkGetPhysicalDeviceProperties;
PFN_vkEnumerateDeviceExtensionProperties p_vkEnumerateDeviceExtensionProperties;
PFN_vkEnumerateInstanceExtensionProperties p_vkEnumerateInstanceExtensionProperties;

static void *vulkan;

BOOL load_vulkan(void)
{
    if (vulkan) return TRUE;
    if (!(vulkan = dlopen( "libvulkan.so.1", RTLD_NOW )) &&
        !(vulkan = dlopen( "libvulkan.so", RTLD_NOW )))
    {
        ERR( "Unable to open libvulkan.so.1\n" );
        return FALSE;
    }

#define LOAD_FUNC( name )                                                       \
    if (!(p_##name = (decltype(p_##name))dlsym( vulkan, #name )))               \
    {                                                                           \
        ERR( "%s not found.\n", #name );                                        \
        dlclose( vulkan );                                                      \
        vulkan = NULL;                                                          \
        return FALSE;                                                           \
    }

    LOAD_FUNC( vkCreateInstance )
    LOAD_FUNC( vkDestroyInstance )
    LOAD_FUNC( vkEnumeratePhysicalDevices )
    LOAD_FUNC( vkGetPhysicalDeviceProperties )
    LOAD_FUNC( vkEnumerateDeviceExtensionProperties )
    LOAD_FUNC( vkEnumerateInstanceExtensionProperties )

#undef LOAD_FUNC

    return TRUE;
}

static void *vrclient;

static UINT asciiz_to_unicode( WCHAR *dst, const char *src )
{
    WCHAR *p = dst;
    while ((*p++ = *src++));
    return (p - dst) * sizeof(WCHAR);
}

static BOOL set_reg_value( HKEY hkey, const WCHAR *name, UINT type, const void *value, DWORD count )
{
    unsigned short name_size = name ? lstrlenW( name ) * sizeof(WCHAR) : 0;
    UNICODE_STRING nameW = { name_size, name_size, (WCHAR *)name };
    return !NtSetValueKey( hkey, &nameW, 0, type, value, count );
}

static void set_reg_ascii_dword( HKEY hkey, const char *name, DWORD value )
{
    WCHAR nameW[64], valueW[128];
    asciiz_to_unicode( nameW, name );
    set_reg_value( hkey, nameW, REG_DWORD, &value, sizeof(value) );
}

static BOOL set_reg_ascii_str( HKEY hkey, const char *name, const char *value )
{
    size_t len = strlen( value ) + 1;
    WCHAR nameW[64], *valueW;
    BOOL ret;

    if (!(valueW = (WCHAR *)malloc( len * sizeof(*valueW) ))) return FALSE;
    asciiz_to_unicode( valueW, value );
    asciiz_to_unicode( nameW, name );
    ret = set_reg_value( hkey, nameW, REG_SZ, valueW, len * sizeof(*valueW) );
    free( valueW );
    return ret;
}

template<typename Query>
static bool query_runtime_extensions( Query query, std::string &extensions )
{
    extensions.clear();
    for (unsigned int type = 0; type < 2; ++type)
    {
        std::vector<char> buffer( 4096 );
        bool complete = false;
        for (unsigned int retry = 0; retry < 4; ++retry)
        {
            uint32_t length = 0;
            bool success = query( type, buffer.size(), buffer.data(), &length );
            if (length > buffer.size())
            {
                if (length > 1024 * 1024) break;
                buffer.resize( length );
                continue;
            }
            if (!success) break;
            const char *end = (const char *)memchr( buffer.data(), 0, buffer.size() );
            if (!end) break;
            if (end != buffer.data())
            {
                if (!extensions.empty()) extensions += ' ';
                extensions.append( buffer.data(), end - buffer.data() );
            }
            complete = true;
            break;
        }
        if (!complete && !type) return false;
    }
    return true;
}

template<typename Query>
static bool query_compositor_extensions( Query query, std::string &extensions )
{
    uint32_t length = query( nullptr, 0 );
    extensions.clear();
    if (!length) return true;
    if (length > 1024 * 1024) return false;

    std::vector<char> buffer( length );
    for (unsigned int retry = 0; retry < 4; ++retry)
    {
        length = query( buffer.data(), buffer.size() );
        if (length > buffer.size())
        {
            if (length > 1024 * 1024) return false;
            buffer.resize( length );
            continue;
        }
        const char *end = (const char *)memchr( buffer.data(), 0, buffer.size() );
        if (!end) return false;
        extensions.assign( buffer.data(), end - buffer.data() );
        return true;
    }
    return false;
}

template<typename Query>
static bool query_supported_extensions( Query query, std::vector<VkExtensionProperties> &supported )
{
    for (unsigned int retry = 0; retry < 4; ++retry)
    {
        uint32_t count = 0;
        if (query( &count, nullptr ) != VK_SUCCESS) return false;
        supported.resize( count );
        if (!count) return true;
        VkResult res = query( &count, supported.data() );
        if (res == VK_SUCCESS)
        {
            supported.resize( count );
            return true;
        }
        if (res != VK_INCOMPLETE) return false;
    }
    return false;
}

static std::vector<std::string> filter_extensions( const std::string &extensions,
                                                   const std::vector<VkExtensionProperties> &supported )
{
    std::istringstream stream( extensions );
    std::vector<std::string> list;
    std::string extension;

    while (stream >> extension)
    {
        auto it = std::find_if( supported.begin(), supported.end(), [&](const VkExtensionProperties &prop)
        {
            return extension == prop.extensionName;
        } );
        if (it == supported.end())
            WARN( "Extension %s is not supported, skipping.\n", debugstr_a(extension.c_str()) );
        else if (std::find( list.begin(), list.end(), extension ) == list.end())
            list.push_back( extension );
    }
    return list;
}

static std::string map_extensions( const std::vector<std::string> &exts, bool map = true )
{
    static const struct
    {
        const char *unix_ext;
        const char *win32_ext;
    } mappings[] =
    {
        { "VK_KHR_external_memory_fd", "VK_KHR_external_memory_win32" },
        { "VK_KHR_external_semaphore_fd", "VK_KHR_external_semaphore_win32" },
        { "VK_KHR_external_fence_fd", "VK_KHR_external_fence_win32" },
    };
    std::string result;

    for (const auto &extension : exts)
    {
        const char *name = extension.c_str();
        if (map)
        {
            for (const auto &mapping : mappings)
                if (extension == mapping.unix_ext)
                {
                    name = mapping.win32_ext;
                    break;
                }
        }
        if (!result.empty()) result += ' ';
        result += name;
    }
    return result;
}

static int vk_device_rank( VkPhysicalDeviceType type )
{
    switch (type)
    {
        case VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU: return 3;
        case VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU: return 2;
        default: return 0;
    }
}

template< typename Params >
static NTSTATUS vrclient_init_registry( Params *params, bool wow64 )
{
    VkApplicationInfo app_info =
    {
        .sType = VK_STRUCTURE_TYPE_APPLICATION_INFO,
        .pApplicationName = "proton_vrhelper",
        .applicationVersion = 1,
        .pEngineName = "proton_vrhelper",
        .engineVersion = 1,
        .apiVersion = VK_MAKE_VERSION(1, 1, 0),
    };
    VkInstanceCreateInfo inst_info =
    {
        .sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO,
        .pApplicationInfo = &app_info,
    };

    u_IVRRuntimeInformation_IVRRuntimeInformation_001 *runtime_info = nullptr;
    u_IVRClientCore_IVRClientCore_003 *client_core = nullptr;
    u_IVRCompositor_IVRCompositor_028 *compositor = nullptr;
    VkInstance vk_instance = VK_NULL_HANDLE;
    bool vr_initialized = false;
    uint32_t error;
    int return_code;

    TRACE( "Starting VR info initialization.\n" );
    params->_ret = false;
    if (!load_vulkan()) return 0;

    auto initialize = [&]() -> bool
    {
        std::vector<VkExtensionProperties> supported;
        std::vector<VkPhysicalDevice> devices;
        std::vector<const char *> instance_names;
        std::string extensions, best_name, best_extensions;
        uint32_t device_count;
        int best_device_rank = 0;
        VkResult res;

        if (!(client_core = (u_IVRClientCore_IVRClientCore_003 *)p_VRClientCoreFactory( "IVRClientCore_003", &return_code )))
        {
            ERR( "Could not get IVRClientCore, error %d.\n", return_code );
            return false;
        }

        if ((error = client_core->Init( VRApplication_Background, NULL )))
        {
            if (error == VRInitError_Init_NoServerForBackgroundApp) TRACE( "VR server is not available.\n" );
            else ERR( "VR init failed, error %u.\n", error );
            runtime_info = (u_IVRRuntimeInformation_IVRRuntimeInformation_001 *)client_core->GetGenericInterface( "IVRRuntimeInformation_001", &error );
            if (!runtime_info) return false;
        }
        else vr_initialized = true;

        set_reg_ascii_dword( params->vr_key, "is_hmd_present", !!client_core->BIsHmdPresent() );
        if (!runtime_info && !(compositor = (u_IVRCompositor_IVRCompositor_028 *)client_core->GetGenericInterface( "IVRCompositor_028", &error )))
        {
            ERR( "Could not get compositor, error %u.\n", error );
            return false;
        }

        if (compositor)
        {
            if (!query_compositor_extensions( [&](char *buffer, uint32_t size)
                { return compositor->GetVulkanInstanceExtensionsRequired( buffer, size ); }, extensions )) return false;
        }
        else if (!query_runtime_extensions( [&](uint32_t type, uint32_t size, char *buffer, uint32_t *length)
            { return runtime_info->GetRequestedVulkanInstanceExtensions( type, size, buffer, length ); }, extensions ))
            return false;

        if (!query_supported_extensions( [&](uint32_t *count, VkExtensionProperties *props)
            { return p_vkEnumerateInstanceExtensionProperties( NULL, count, props ); }, supported )) return false;

        const auto instance_extensions = filter_extensions( extensions, supported );
        for (const auto &extension : instance_extensions) instance_names.push_back( extension.c_str() );
        inst_info.enabledExtensionCount = instance_names.size();
        inst_info.ppEnabledExtensionNames = instance_names.data();
        if ((res = p_vkCreateInstance( &inst_info, NULL, &vk_instance )) != VK_SUCCESS)
        {
            ERR( "Could not create VK instance, res %d.\n", res );
            return false;
        }

        if (!set_reg_ascii_str( params->vr_key, "unmapped_openvr_vulkan_instance_extensions",
                               map_extensions( instance_extensions, false ).c_str() ) ||
            !set_reg_ascii_str( params->vr_key, "openvr_vulkan_instance_extensions",
                               map_extensions( instance_extensions ).c_str() )) return false;

        if (p_vkEnumeratePhysicalDevices( vk_instance, &device_count, NULL ) != VK_SUCCESS) return false;
        devices.resize( device_count );
        if (device_count && p_vkEnumeratePhysicalDevices( vk_instance, &device_count, devices.data() ) != VK_SUCCESS) return false;
        devices.resize( device_count );

        for (VkPhysicalDevice device : devices)
        {
            VkPhysicalDeviceProperties prop;
            char name[64];
            int rank;

            p_vkGetPhysicalDeviceProperties( device, &prop );
            if (prop.apiVersion < VK_MAKE_VERSION( 1, 1, 0 )) continue;

            if (!query_supported_extensions( [&](uint32_t *count, VkExtensionProperties *props)
                { return p_vkEnumerateDeviceExtensionProperties( device, NULL, count, props ); }, supported )) return false;

            if (compositor)
            {
                if (!query_compositor_extensions( [&](char *buffer, uint32_t size)
                    { return compositor->GetVulkanDeviceExtensionsRequired( device, buffer, size ); }, extensions )) continue;
            }
            else if (!query_runtime_extensions( [&](uint32_t type, uint32_t size, char *buffer, uint32_t *length)
                { return runtime_info->GetRequestedVulkanDeviceExtensions( type, size, buffer, length ); }, extensions ))
                continue;

            const auto device_extensions = filter_extensions( extensions, supported );
            if (!compositor && (rank = vk_device_rank( prop.deviceType )) > best_device_rank)
            {
                snprintf( name, sizeof(name), "unmapped_PCIID:%04x:%04x", prop.vendorID, (uint16_t)prop.deviceID );
                best_name = name;
                best_extensions = map_extensions( device_extensions, false );
                best_device_rank = rank;
            }

            snprintf( name, sizeof(name), "PCIID:%04x:%04x", prop.vendorID, (uint16_t)prop.deviceID );
            if (!set_reg_ascii_str( params->vr_key, name, map_extensions( device_extensions ).c_str() )) return false;
        }

        if (!best_name.empty())
        {
            if (!set_reg_ascii_str( params->vr_key, best_name.c_str(), best_extensions.c_str() ) ||
                !set_reg_ascii_str( params->vr_key, "best_guess_vr_device", best_name.c_str() )) return false;
        }
        return true;
    };

    try { params->_ret = initialize(); }
    catch (const std::bad_alloc &) { ERR( "Unable to allocate VR extension information.\n" ); }

    if (vk_instance) p_vkDestroyInstance( vk_instance, NULL );
    if (vr_initialized || runtime_info) client_core->Cleanup();
    dlclose( vulkan );
    vulkan = NULL;
    return 0;
}

template< typename Params >
static NTSTATUS vrclient_init( Params *params, bool wow64 )
{

    params->_ret = false;

    if (vrclient)
    {
        params->_ret = true;
        return 0;
    }

#if defined(__x86_64__)
    static const char arch_dir[] = "/linux64";
#elif defined(__aarch64__)
    static const char arch_dir[] = "/linuxarm64";
#else
    static const char arch_dir[] = "";
#endif

    std::string vrclient_path = std::string( params->runtime_unix_path ) + "/bin" + arch_dir + "/vrclient.so";
    if (!(vrclient = dlopen( vrclient_path.c_str(), RTLD_NOW )))
    {
        TRACE( "unable to load %s\n", vrclient_path.c_str() );
        return 0;
    }

#define LOAD_FUNC( x )                                      \
    if (!(p_##x = (decltype(p_##x))dlsym( vrclient, #x )))  \
    {                                                       \
        ERR( "unable to load " #x "\n" );                   \
        return 0;                                          \
    }

    LOAD_FUNC( HmdSystemFactory );
    LOAD_FUNC( VRClientCoreFactory );

#undef LOAD_FUNC

    params->_ret = true;
    return 0;
}

template< typename Params >
static NTSTATUS vrclient_unload( Params *params, bool wow64 )
{
    if (vrclient) dlclose( vrclient );
    vrclient = NULL;
    p_HmdSystemFactory = NULL;
    p_VRClientCoreFactory = NULL;
    if (vulkan) dlclose( vulkan );
    vulkan = NULL;
    return 0;
}

template< typename Params >
static NTSTATUS vrclient_HmdSystemFactory( Params *params, bool wow64 )
{
    params->_ret = p_HmdSystemFactory( params->name, params->return_code );
    return 0;
}

template< typename Params >
static NTSTATUS vrclient_VRClientCoreFactory( Params *params, bool wow64 )
{
    params->_ret = p_VRClientCoreFactory( params->name, params->return_code );
    return 0;
}

template< typename Iface, typename Params >
static NTSTATUS IVRTrackedCamera_GetVideoStreamFrame( Iface *iface, Params *params, bool wow64 )
{
    using w_camera_type = std::remove_const_t< std::remove_reference_t< decltype(*params->_ret) > >;
    u_CameraVideoStreamFrame_t_0914 camera = *iface->GetVideoStreamFrame( params->nDeviceIndex );
    *(w_camera_type *)(&*params->_ret) = camera;
    return 0;
}

namespace std
{
template<> struct hash< struct u_buffer >
{
    using argument_type = struct u_buffer;
    using result_type = std::size_t;
    result_type operator()( argument_type const& buf ) const { return buf.ptr; }
};
}

static pthread_mutex_t buffer_cache_lock = PTHREAD_MUTEX_INITIALIZER;
static std::unordered_map< struct u_buffer, void * > buffer_cache;

template< typename Params >
static NTSTATUS vrclient_get_unix_buffer( Params *params, bool wow64 )
{
    struct cache_entry *entry;
    struct rb_entry *ptr;

    pthread_mutex_lock( &buffer_cache_lock );
    auto iter = buffer_cache.find( params->buf );
    if (iter != buffer_cache.end()) params->ptr = iter->second;
    else
    {
        memcpy( params->ptr, (char *)params->buf, params->buf.len );
        buffer_cache[params->buf] = params->ptr;
    }
    pthread_mutex_unlock( &buffer_cache_lock );

    return 0;
}

#if defined(__x86_64__) || defined(__aarch64__)
#define VRCLIENT_UNIX_WOW64_FUNC( name ) \
    NTSTATUS wow64_ ## name( void *args ) { return name( (struct wow64_ ## name ## _params *)args, true ); }
#else /* defined(__x86_64__) || defined(__aarch64__) */
#define VRCLIENT_UNIX_WOW64_FUNC( name )
#endif /* defined(__x86_64__) || defined(__aarch64__) */

#define VRCLIENT_UNIX_FUNC( name ) \
    NTSTATUS name( void *args ) { return name( (struct name ## _params *)args, false ); } \
    VRCLIENT_UNIX_WOW64_FUNC( name )

VRCLIENT_UNIX_FUNC( vrclient_init );
VRCLIENT_UNIX_FUNC( vrclient_init_registry );
VRCLIENT_UNIX_FUNC( vrclient_unload );
VRCLIENT_UNIX_FUNC( vrclient_HmdSystemFactory );
VRCLIENT_UNIX_FUNC( vrclient_VRClientCoreFactory );
VRCLIENT_UNIX_FUNC( vrclient_get_unix_buffer );

VRCLIENT_UNIX_IMPL( IVRTrackedCamera, 001, GetVideoStreamFrame );

/* manual conversion functions */
static void *alloc_low_mem( ULONG_PTR size )
{
    SYSTEM_BASIC_INFORMATION info;
    ULONG_PTR zero_bits;
    void *ret = NULL;

    NtQuerySystemInformation(SystemEmulationBasicInformation, &info, sizeof(info), NULL);
    zero_bits = (ULONG_PTR)info.HighestUserAddress | 0x7fffffff;
    NtAllocateVirtualMemory( GetCurrentProcess(), &ret, zero_bits, &size, MEM_COMMIT, PAGE_READWRITE );
    return ret;
}

#if defined(__x86_64__) || defined(__aarch64__)
w32_HiddenAreaMesh_t::operator u64_HiddenAreaMesh_t() const
{
    u64_HiddenAreaMesh_t ret;
    ret.pVertexData = this->pVertexData;
    ret.unTriangleCount = this->unTriangleCount;
    return ret;
}

u64_HiddenAreaMesh_t::operator w32_HiddenAreaMesh_t() const
{
    w32_HiddenAreaMesh_t ret;
    HmdVector2_t *ret_ptr;
    unsigned int size;

    size = this->unTriangleCount * 3 * sizeof(*this->pVertexData);
    ret_ptr = (HmdVector2_t *)alloc_low_mem( size );
    memcpy( ret_ptr, this->pVertexData, size );
    ret.pVertexData = ret_ptr;
    ret.unTriangleCount = this->unTriangleCount;
    return ret;
}

static uint8_t *copy_texture_map_data( const uint8_t *src, unsigned int width, unsigned int height, unsigned int mips,
                                       int format )
{
    unsigned int size = 0, i;
    uint8_t *ret;

    if (format) FIXME( "Unhandled format %d.\n", format );

    for (i = 0; i < mips; ++i)
    {
        size += width * height;
        if (width > 1) width >>= 1;
        if (height > 1) height >>= 1;
    }
    size *= 4;
    ret = (uint8_t *)alloc_low_mem( size );
    memcpy( ret, src, size );
    return ret;
}

w32_RenderModel_TextureMap_t_1237::operator u64_RenderModel_TextureMap_t_1237() const
{
    u64_RenderModel_TextureMap_t_1237 ret;
    ret.unWidth = this->unWidth;
    ret.unHeight = this->unHeight;
    ret.rubTextureMapData = this->rubTextureMapData;
    ret.format = this->format;
    ret.unMipLevels = this->unMipLevels;
    return ret;
}

u64_RenderModel_TextureMap_t_1237::operator w32_RenderModel_TextureMap_t_1237() const
{
    w32_RenderModel_TextureMap_t_1237 ret;
    ret.unWidth = this->unWidth;
    ret.unHeight = this->unHeight;
    ret.rubTextureMapData = copy_texture_map_data( this->rubTextureMapData, unWidth, unHeight, unMipLevels, format );
    ret.format = this->format;
    ret.unMipLevels = this->unMipLevels;
    return ret;
}

w32_RenderModel_TextureMap_t_11111::operator u64_RenderModel_TextureMap_t_11111() const
{
    u64_RenderModel_TextureMap_t_11111 ret;
    ret.unWidth = this->unWidth;
    ret.unHeight = this->unHeight;
    ret.rubTextureMapData = this->rubTextureMapData;
    ret.format = this->format;
    return ret;
}

u64_RenderModel_TextureMap_t_11111::operator w32_RenderModel_TextureMap_t_11111() const
{
    w32_RenderModel_TextureMap_t_11111 ret;
    ret.unWidth = this->unWidth;
    ret.unHeight = this->unHeight;
    ret.rubTextureMapData = copy_texture_map_data( this->rubTextureMapData, unWidth, unHeight, 1, format );
    ret.format = this->format;
    return ret;
}

w32_RenderModel_TextureMap_t_090::operator u64_RenderModel_TextureMap_t_090() const
{
    u64_RenderModel_TextureMap_t_090 ret;
    ret.unWidth = this->unWidth;
    ret.unHeight = this->unHeight;
    ret.rubTextureMapData = this->rubTextureMapData;
    return ret;
}

u64_RenderModel_TextureMap_t_090::operator w32_RenderModel_TextureMap_t_090() const
{
    w32_RenderModel_TextureMap_t_090 ret;
    ret.unWidth = this->unWidth;
    ret.unHeight = this->unHeight;
    ret.rubTextureMapData = copy_texture_map_data( this->rubTextureMapData, unWidth, unHeight, 1, 0 );
    return ret;
}

w32_RenderModel_t_0912::operator u64_RenderModel_t_0912() const
{
    u64_RenderModel_t_0912 ret;
    ret.rVertexData = this->rVertexData;
    ret.unVertexCount = this->unVertexCount;
    ret.rIndexData = this->rIndexData;
    ret.unTriangleCount = this->unTriangleCount;
    ret.diffuseTextureId = this->diffuseTextureId;
    return ret;
}

u64_RenderModel_t_0912::operator w32_RenderModel_t_0912() const
{
    w32_RenderModel_t_0912 ret;
    unsigned int size;
    BYTE *data;

    size = unVertexCount * sizeof(*rVertexData) + unTriangleCount * 3 * sizeof(*rIndexData);
    data = (BYTE *)alloc_low_mem( size );
    ret.rVertexData = (RenderModel_Vertex_t *)data;
    memcpy( data, this->rVertexData, unVertexCount * sizeof(*rVertexData) );
    data += unVertexCount * sizeof(*rVertexData);
    ret.unVertexCount = this->unVertexCount;
    ret.rIndexData = (uint16_t *)data;
    memcpy( data, this->rIndexData, unTriangleCount * 3 * sizeof(*rIndexData) );
    ret.unTriangleCount = this->unTriangleCount;

    ret.diffuseTextureId = this->diffuseTextureId;
    return ret;
}

w32_RenderModel_t_090::operator u64_RenderModel_t_090() const
{
    u64_RenderModel_t_090 ret;
    ret.ulInternalHandle = this->ulInternalHandle;
    ret.rVertexData = this->rVertexData;
    ret.unVertexCount = this->unVertexCount;
    ret.rIndexData = this->rIndexData;
    ret.unTriangleCount = this->unTriangleCount;
    ret.diffuseTexture = this->diffuseTexture;
    return ret;
}

u64_RenderModel_t_090::operator w32_RenderModel_t_090() const
{
    w32_RenderModel_t_090 ret;
    unsigned int size;
    BYTE *data;

    ret.ulInternalHandle = this->ulInternalHandle;

    size = unVertexCount * sizeof(*rVertexData) + unTriangleCount * 3 * sizeof(*rIndexData);
    data = (BYTE *)alloc_low_mem( size );
    ret.rVertexData = (RenderModel_Vertex_t *)data;
    memcpy( data, this->rVertexData, unVertexCount * sizeof(*rVertexData) );
    data += unVertexCount * sizeof(*rVertexData);
    ret.unVertexCount = this->unVertexCount;
    ret.rIndexData = (uint16_t *)data;
    memcpy( data, this->rIndexData, unTriangleCount * 3 * sizeof(*rIndexData) );
    ret.unTriangleCount = this->unTriangleCount;

    ret.diffuseTexture = this->diffuseTexture;
    return ret;
}
#endif
