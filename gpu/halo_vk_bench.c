#include <vulkan/vulkan.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <time.h>
#include <math.h>

typedef struct { double hi; double lo; int32_t e; int32_t pad; } DD;
typedef struct { double hi; float lo; float pad; } G1;
typedef struct { uint64_t hi, lo; } I;

#define CHECK(x) do { VkResult _r = (x); if (_r != VK_SUCCESS) { \
    fprintf(stderr, "Vulkan error %d at %s:%d\n", (int)_r, __FILE__, __LINE__); \
    return 1; } } while (0)

static double now_s(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec + (double)ts.tv_nsec * 1e-9;
}

static int find_mem_type(VkPhysicalDevice phys, uint32_t type_bits, VkMemoryPropertyFlags props) {
    VkPhysicalDeviceMemoryProperties mp;
    vkGetPhysicalDeviceMemoryProperties(phys, &mp);
    for (uint32_t i = 0; i < mp.memoryTypeCount; ++i) {
        if ((type_bits & (1u << i)) && ((mp.memoryTypes[i].propertyFlags & props) == props))
            return (int)i;
    }
    return -1;
}

static int create_buf(VkDevice dev, VkPhysicalDevice phys, VkDeviceSize size,
                      VkBufferUsageFlags usage, VkBuffer *buf, VkDeviceMemory *mem, void **mapped) {
    VkBufferCreateInfo bi = {0};
    bi.sType = VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO;
    bi.size = size;
    bi.usage = usage;
    bi.sharingMode = VK_SHARING_MODE_EXCLUSIVE;
    CHECK(vkCreateBuffer(dev, &bi, NULL, buf));
    VkMemoryRequirements req;
    vkGetBufferMemoryRequirements(dev, *buf, &req);
    int mt = find_mem_type(phys, req.memoryTypeBits,
                           VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT);
    if (mt < 0) { fprintf(stderr, "no host-visible memory type\n"); return 1; }
    VkMemoryAllocateInfo ai = {0};
    ai.sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO;
    ai.allocationSize = req.size;
    ai.memoryTypeIndex = (uint32_t)mt;
    CHECK(vkAllocateMemory(dev, &ai, NULL, mem));
    CHECK(vkBindBufferMemory(dev, *buf, *mem, 0));
    if (mapped) CHECK(vkMapMemory(dev, *mem, 0, size, 0, mapped));
    return 0;
}

int main(int argc, char **argv) {
    if (argc < 6) {
        fprintf(stderr, "usage: %s dd|f32 op shader.spv lanes reps\n", argv[0]);
        return 2;
    }
    int is_dd = strcmp(argv[1], "dd") == 0;
    int is_g1 = strcmp(argv[1], "g1") == 0;
    int is_int = strcmp(argv[1], "int") == 0;
    int need64 = is_dd || is_g1 || is_int;
    int op = atoi(argv[2]);
    const char *spv_path = argv[3];
    uint32_t lanes = (uint32_t)strtoul(argv[4], NULL, 10);
    int reps = atoi(argv[5]);
    if (lanes == 0 || lanes % 64 != 0 || reps < 1) return 2;

    VkApplicationInfo app = {0};
    app.sType = VK_STRUCTURE_TYPE_APPLICATION_INFO;
    app.pApplicationName = "halo-vk-bench";
    app.applicationVersion = 1;
    app.pEngineName = "none";
    app.engineVersion = 1;
    app.apiVersion = VK_API_VERSION_1_1;
    VkInstanceCreateInfo ici = {0};
    ici.sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO;
    ici.pApplicationInfo = &app;
    VkInstance inst;
    CHECK(vkCreateInstance(&ici, NULL, &inst));

    uint32_t np = 0;
    CHECK(vkEnumeratePhysicalDevices(inst, &np, NULL));
    if (np == 0) { fprintf(stderr, "no Vulkan physical device\n"); return 1; }
    VkPhysicalDevice *phys_arr = calloc(np, sizeof(VkPhysicalDevice));
    CHECK(vkEnumeratePhysicalDevices(inst, &np, phys_arr));
    VkPhysicalDevice phys = phys_arr[0];
    VkPhysicalDeviceProperties props;
    vkGetPhysicalDeviceProperties(phys, &props);

    VkPhysicalDeviceDriverProperties dprops = {0};
    dprops.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_DRIVER_PROPERTIES;
    VkPhysicalDeviceProperties2 p2 = {0};
    p2.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2;
    p2.pNext = &dprops;
    vkGetPhysicalDeviceProperties2(phys, &p2);

    printf("DEVICE %s\n", props.deviceName);
    printf("DRIVERNAME %s\n", dprops.driverName);
    printf("DRIVERINFO %s\n", dprops.driverInfo);
    printf("APIVERSION %u.%u.%u\n", VK_VERSION_MAJOR(props.apiVersion),
           VK_VERSION_MINOR(props.apiVersion), VK_VERSION_PATCH(props.apiVersion));

    VkPhysicalDeviceFeatures feats;
    vkGetPhysicalDeviceFeatures(phys, &feats);
    VkPhysicalDeviceFeatures enabled = {0};
    if (need64) {
        if (!feats.shaderFloat64 || !feats.shaderInt64) {
            fprintf(stderr, "device lacks shaderFloat64 or shaderInt64\n");
            return 1;
        }
        enabled.shaderFloat64 = VK_TRUE;
        enabled.shaderInt64 = VK_TRUE;
    }

    uint32_t nq = 0;
    vkGetPhysicalDeviceQueueFamilyProperties(phys, &nq, NULL);
    VkQueueFamilyProperties *qprops = calloc(nq, sizeof(VkQueueFamilyProperties));
    vkGetPhysicalDeviceQueueFamilyProperties(phys, &nq, qprops);
    uint32_t qfam = UINT32_MAX;
    for (uint32_t i = 0; i < nq; ++i) {
        if (qprops[i].queueFlags & VK_QUEUE_COMPUTE_BIT) { qfam = i; break; }
    }
    if (qfam == UINT32_MAX) { fprintf(stderr, "no compute queue\n"); return 1; }

    float prio = 1.0f;
    VkDeviceQueueCreateInfo qci = {0};
    qci.sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO;
    qci.queueFamilyIndex = qfam;
    qci.queueCount = 1;
    qci.pQueuePriorities = &prio;
    VkDeviceCreateInfo dci = {0};
    dci.sType = VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO;
    dci.queueCreateInfoCount = 1;
    dci.pQueueCreateInfos = &qci;
    dci.pEnabledFeatures = &enabled;
    VkDevice dev;
    CHECK(vkCreateDevice(phys, &dci, NULL, &dev));
    VkQueue queue;
    vkGetDeviceQueue(dev, qfam, 0, &queue);

    size_t elem = is_dd ? sizeof(DD) : (is_g1 ? sizeof(G1) : (is_int ? sizeof(I) : sizeof(float)));
    VkDeviceSize bytes = (VkDeviceSize)elem * lanes;
    VkBuffer bufs[3];
    VkDeviceMemory mems[3];
    void *maps[3] = {0, 0, 0};
    for (int i = 0; i < 3; ++i) {
        CHECK(create_buf(dev, phys, bytes, VK_BUFFER_USAGE_STORAGE_BUFFER_BIT,
                         &bufs[i], &mems[i], need64 ? &maps[i] : (i == 2 ? &maps[i] : NULL)));
    }
    if (!need64) {
        CHECK(vkMapMemory(dev, mems[0], 0, bytes, 0, &maps[0]));
        CHECK(vkMapMemory(dev, mems[1], 0, bytes, 0, &maps[1]));
    }

    if (is_dd) {
        DD *a = (DD *)maps[0], *b = (DD *)maps[1], *o = (DD *)maps[2];
        for (uint32_t i = 0; i < lanes; ++i) {
            a[i].hi = 0.75 + (double)(i % 1024u) * 1e-6;
            a[i].lo = 1e-18;
            a[i].e = 1;
            a[i].pad = 0;
            b[i].hi = 0.5 + (double)(i % 512u) * 1e-6;
            b[i].lo = 0.0;
            b[i].e = 1;
            b[i].pad = 0;
            o[i].hi = 0.0; o[i].lo = 0.0; o[i].e = 0; o[i].pad = 0;
        }
    } else if (is_g1) {
        G1 *a = (G1 *)maps[0], *b = (G1 *)maps[1], *o = (G1 *)maps[2];
        for (uint32_t i = 0; i < lanes; ++i) {
            a[i].hi = 0.75 + (double)(i % 1024u) * 1e-6;
            a[i].lo = 0.0f; a[i].pad = 0.0f;
            b[i].hi = 0.5 + (double)(i % 512u) * 1e-6;
            b[i].lo = 0.0f; b[i].pad = 0.0f;
            o[i].hi = 0.0; o[i].lo = 0.0f; o[i].pad = 0.0f;
        }
    } else if (is_int) {
        I *a = (I *)maps[0], *b = (I *)maps[1], *o = (I *)maps[2];
        for (uint32_t i = 0; i < lanes; ++i) {
            double av = 0.75 + (double)(i % 1024u) * 1e-6;
            double bv = 0.5 + (double)(i % 512u) * 1e-6;
            int ae, be;
            double am = frexp(av, &ae), bm = frexp(bv, &be);
            uint64_t at = (uint64_t)(am * 9007199254740992.0);
            uint64_t bt = (uint64_t)(bm * 9007199254740992.0);
            a[i].hi = (1ULL << 63) | (((uint64_t)(ae + 524288) & 0xfffffULL) << 42) | (at >> 11);
            a[i].lo = at << 53;
            b[i].hi = (1ULL << 63) | (((uint64_t)(be + 524288) & 0xfffffULL) << 42) | (bt >> 11);
            b[i].lo = bt << 53;
            o[i].hi = 0; o[i].lo = 0;
        }
    } else {
        float *a = (float *)maps[0], *b = (float *)maps[1], *o = (float *)maps[2];
        for (uint32_t i = 0; i < lanes; ++i) {
            a[i] = 1.5f + (float)(i % 1024u) * 1e-6f;
            b[i] = 1.0f + (float)(i % 512u) * 1e-6f;
            o[i] = 0.0f;
        }
    }

    VkDescriptorSetLayoutBinding binds[3];
    memset(binds, 0, sizeof(binds));
    for (int i = 0; i < 3; ++i) {
        binds[i].binding = (uint32_t)i;
        binds[i].descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER;
        binds[i].descriptorCount = 1;
        binds[i].stageFlags = VK_SHADER_STAGE_COMPUTE_BIT;
    }
    VkDescriptorSetLayoutCreateInfo dlci = {0};
    dlci.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO;
    dlci.bindingCount = 3;
    dlci.pBindings = binds;
    VkDescriptorSetLayout dsl;
    CHECK(vkCreateDescriptorSetLayout(dev, &dlci, NULL, &dsl));

    VkDescriptorPoolSize psz = {0};
    psz.type = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER;
    psz.descriptorCount = 3;
    VkDescriptorPoolCreateInfo dpci = {0};
    dpci.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO;
    dpci.maxSets = 1;
    dpci.poolSizeCount = 1;
    dpci.pPoolSizes = &psz;
    VkDescriptorPool dpool;
    CHECK(vkCreateDescriptorPool(dev, &dpci, NULL, &dpool));
    VkDescriptorSetLayout layouts[1] = {dsl};
    VkDescriptorSetAllocateInfo dsai = {0};
    dsai.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO;
    dsai.descriptorPool = dpool;
    dsai.descriptorSetCount = 1;
    dsai.pSetLayouts = layouts;
    VkDescriptorSet dset;
    CHECK(vkAllocateDescriptorSets(dev, &dsai, &dset));
    VkDescriptorBufferInfo dbi[3];
    VkWriteDescriptorSet writes[3];
    memset(writes, 0, sizeof(writes));
    for (int i = 0; i < 3; ++i) {
        dbi[i].buffer = bufs[i];
        dbi[i].offset = 0;
        dbi[i].range = bytes;
        writes[i].sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET;
        writes[i].dstSet = dset;
        writes[i].dstBinding = (uint32_t)i;
        writes[i].descriptorCount = 1;
        writes[i].descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER;
        writes[i].pBufferInfo = &dbi[i];
    }
    vkUpdateDescriptorSets(dev, 3, writes, 0, NULL);

    FILE *sf = fopen(spv_path, "rb");
    if (!sf) { fprintf(stderr, "cannot open %s\n", spv_path); return 1; }
    fseek(sf, 0, SEEK_END);
    long sz = ftell(sf);
    fseek(sf, 0, SEEK_SET);
    uint32_t *code = malloc((size_t)sz);
    if (fread(code, 1, (size_t)sz, sf) != (size_t)sz) { fprintf(stderr, "short read\n"); return 1; }
    fclose(sf);
    VkShaderModuleCreateInfo smci = {0};
    smci.sType = VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO;
    smci.codeSize = (size_t)sz;
    smci.pCode = code;
    VkShaderModule sm;
    CHECK(vkCreateShaderModule(dev, &smci, NULL, &sm));

    VkPipelineLayoutCreateInfo plci = {0};
    plci.sType = VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO;
    plci.setLayoutCount = 1;
    plci.pSetLayouts = layouts;
    VkPipelineLayout pl;
    CHECK(vkCreatePipelineLayout(dev, &plci, NULL, &pl));

    VkComputePipelineCreateInfo cpci = {0};
    cpci.sType = VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO;
    cpci.stage.sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
    cpci.stage.stage = VK_SHADER_STAGE_COMPUTE_BIT;
    cpci.stage.module = sm;
    cpci.stage.pName = "main";
    cpci.layout = pl;
    VkPipeline pipe;
    CHECK(vkCreateComputePipelines(dev, VK_NULL_HANDLE, 1, &cpci, NULL, &pipe));

    VkCommandPoolCreateInfo cpi = {0};
    cpi.sType = VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO;
    cpi.queueFamilyIndex = qfam;
    VkCommandPool cpool;
    CHECK(vkCreateCommandPool(dev, &cpi, NULL, &cpool));
    VkCommandBufferAllocateInfo cbai = {0};
    cbai.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO;
    cbai.commandPool = cpool;
    cbai.level = VK_COMMAND_BUFFER_LEVEL_PRIMARY;
    cbai.commandBufferCount = 1;
    VkCommandBuffer cmd;
    CHECK(vkAllocateCommandBuffers(dev, &cbai, &cmd));

    VkFenceCreateInfo fci = {0};
    fci.sType = VK_STRUCTURE_TYPE_FENCE_CREATE_INFO;
    VkFence fence;
    CHECK(vkCreateFence(dev, &fci, NULL, &fence));

    VkCommandBufferBeginInfo cbbi = {0};
    cbbi.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO;
    cbbi.flags = VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT;
    CHECK(vkBeginCommandBuffer(cmd, &cbbi));
    vkCmdBindPipeline(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, pipe);
    vkCmdBindDescriptorSets(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, pl, 0, 1, &dset, 0, NULL);
    vkCmdDispatch(cmd, lanes / 64u, 1, 1);
    CHECK(vkEndCommandBuffer(cmd));

    VkSubmitInfo si = {0};
    si.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO;
    si.commandBufferCount = 1;
    si.pCommandBuffers = &cmd;

    // Warmup: small 64-lane dispatch in a separate command buffer.
    VkCommandBuffer wcmd;
    VkCommandBufferAllocateInfo wcbi = cbai;
    wcbi.commandBufferCount = 1;
    CHECK(vkAllocateCommandBuffers(dev, &wcbi, &wcmd));
    CHECK(vkBeginCommandBuffer(wcmd, &cbbi));
    vkCmdBindPipeline(wcmd, VK_PIPELINE_BIND_POINT_COMPUTE, pipe);
    vkCmdBindDescriptorSets(wcmd, VK_PIPELINE_BIND_POINT_COMPUTE, pl, 0, 1, &dset, 0, NULL);
    vkCmdDispatch(wcmd, 1, 1, 1);
    CHECK(vkEndCommandBuffer(wcmd));
    VkSubmitInfo wsi = si;
    wsi.pCommandBuffers = &wcmd;
    CHECK(vkQueueSubmit(queue, 1, &wsi, fence));
    CHECK(vkWaitForFences(dev, 1, &fence, VK_TRUE, UINT64_MAX));
    CHECK(vkResetFences(dev, 1, &fence));

    double times[32];
    if (reps > 32) reps = 32;
    for (int r = 0; r < reps; ++r) {
        double t0 = now_s();
        CHECK(vkQueueSubmit(queue, 1, &si, fence));
        CHECK(vkWaitForFences(dev, 1, &fence, VK_TRUE, UINT64_MAX));
        double t1 = now_s();
        times[r] = t1 - t0;
        CHECK(vkResetFences(dev, 1, &fence));
    }
    // median
    for (int i = 0; i < reps; ++i) for (int j = i + 1; j < reps; ++j) {
        if (times[j] < times[i]) { double t = times[i]; times[i] = times[j]; times[j] = t; }
    }
    double med = (reps % 2) ? times[reps / 2] : 0.5 * (times[reps / 2 - 1] + times[reps / 2]);

    int finite = 0;
    char sample[256];
    if (is_dd) {
        DD *o = (DD *)maps[2];
        for (uint32_t i = 0; i < lanes; ++i)
            if (isfinite(o[i].hi) && isfinite(o[i].lo)) finite++;
        snprintf(sample, sizeof(sample), "%.17g %.17g %d", o[0].hi, o[0].lo, o[0].e);
    } else if (is_g1) {
        G1 *o = (G1 *)maps[2];
        for (uint32_t i = 0; i < lanes; ++i)
            if (isfinite(o[i].hi) && isfinite((double)o[i].lo)) finite++;
        snprintf(sample, sizeof(sample), "%.17g %.9g", o[0].hi, (double)o[0].lo);
    } else if (is_int) {
        I *o = (I *)maps[2];
        for (uint32_t i = 0; i < lanes; ++i)
            if ((o[i].hi >> 63) != 0 || (o[i].hi == 0 && o[i].lo == 0)) finite++;
        snprintf(sample, sizeof(sample), "%016llx %016llx",
                 (unsigned long long)o[0].hi, (unsigned long long)o[0].lo);
    } else {
        float *o = (float *)maps[2];
        for (uint32_t i = 0; i < lanes; ++i) if (isfinite(o[i])) finite++;
        snprintf(sample, sizeof(sample), "%.9g", (double)o[0]);
    }
    printf("TIMES");
    for (int r = 0; r < reps; ++r) printf(" %.6f", times[r]);
    printf("\nMEDIAN %.9f\n", med);
    printf("LANES_PER_SEC %.9g\n", (double)lanes / med);
    printf("FINITE %d\n", finite);
    printf("SAMPLE %s\n", sample);
    printf("STATUS %s\n", finite == (int)lanes ? "OK" : "NONFINITE");
    fflush(stdout);
    return finite == (int)lanes ? 0 : 1;
}
