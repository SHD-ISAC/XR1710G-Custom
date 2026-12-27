#!/usr/bin/env python3
"""Compile prepared forward-path functions with controlled host-side devices.

Check the context API, direct WDMA lookup constraints, bridge FDB egress
selection, and separation between Wi-Fi bridge egress and WDMA lookup.
These tests do not transmit packets.
"""
import argparse
import os
from pathlib import Path
import re
import subprocess
import tempfile


def function(source, name):
    match = re.search(
        r"(?m)^(?:static )?(?:void|int|bool|struct net_device \*)\s*\n?" + name + r"\(",
        source,
    )
    if not match:
        raise RuntimeError(f"Cannot find prepared function {name}")
    start = source.index("{", match.end())
    depth = 1
    end = start + 1
    while depth:
        depth += (source[end] == "{") - (source[end] == "}")
        end += 1
    return source[match.start():end] + "\n"


STUBS = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
typedef unsigned char u8;
typedef uint16_t u16, __be16;
#define ETH_ALEN 6
#define ETH_HLEN 14
#define NET_DEVICE_PATH_STACK_MAX 8
#define WARN_ON_ONCE(x) (x)
#define READ_ONCE(x) (x)
#define rcu_access_pointer(x) (x)
#define PPE_PKT_TYPE_BRIDGE 3
#define BR_STATE_BLOCKING 0
#define BR_STATE_FORWARDING 3
#define BR_MRP_AWARE (1U << 0)
#define BR_PORT_LOCKED (1U << 1)
#define BR_ISOLATED (1U << 2)
#define BR_FDB_LOCAL 0
#define BR_FDB_LOCKED 1
#define CONFIG_NET_SWITCHDEV 1
enum { DEV_PATH_ETHERNET, DEV_PATH_BRIDGE, DEV_PATH_IEEE80211, DEV_PATH_MTK_WDMA };
struct flow_keys { unsigned int sentinel; };
struct net_device;
struct net_device_path_ctx {
    const struct net_device *dev;
    const struct flow_keys *flow;
    u8 daddr[ETH_ALEN];
    bool ieee80211;
};
struct net_device_path {
    int type;
    const struct net_device *dev;
    struct { int wdma_idx, bss, wcid; } mtk_wdma;
};
struct net_device_path_stack { int num_paths; struct net_device_path path[8]; };
struct net_device_ops {
    int (*ndo_fill_forward_path)(struct net_device_path_ctx *, struct net_device_path *);
};
struct net_device {
    const struct net_device_ops *netdev_ops;
    u8 dev_addr[ETH_ALEN];
    bool bridge_port;
};
struct airoha_eth { int unused; };
struct airoha_ppe { struct airoha_eth *eth; };
struct airoha_foe_entry { int unused; };
struct airoha_flow_data { struct { u8 h_dest[6], h_source[6]; } eth; };
struct airoha_wdma_info { int idx, bss, wcid; };
struct ethhdr { u8 h_dest[6], h_source[6]; __be16 h_proto; };
struct sk_buff {
    struct net_device *dev;
    struct ethhdr eth;
    bool vlan_tagged;
    bool offload_fwd_mark;
};
struct net_bridge { struct net_device *dev; };
struct net_bridge_port {
    struct net_bridge *br;
    struct net_device *dev;
    int state;
    unsigned int flags;
    void *backup_port;
    int hwdom;
};
struct net_bridge_fdb_entry {
    struct net_bridge_port *dst;
    unsigned long flags;
};
static struct net_device bridge = {.dev_addr = {2, 0, 0, 0, 0, 10}};
static struct net_device ingress = {.dev_addr = {2, 0, 0, 0, 0, 11}, .bridge_port = true};
static struct net_device wifi = {.dev_addr = {2, 0, 0, 0, 0, 12}, .bridge_port = true};
static struct net_device wired = {.dev_addr = {2, 0, 0, 0, 0, 13}, .bridge_port = true};
static struct net_device *selected;
static struct net_bridge br_inst = {.dev = &bridge};
static struct net_bridge_port port_in = {.br = &br_inst, .dev = &ingress, .state = BR_STATE_FORWARDING};
static struct net_bridge_port port_out = {.br = &br_inst, .dev = &wifi, .state = BR_STATE_FORWARDING};
static struct net_bridge_fdb_entry fdb_src = {.dst = &port_in, .flags = 0};
static struct net_bridge_fdb_entry fdb_dst = {.dst = &port_out, .flags = 0};
static bool path_error, vlan_enabled;
static int rcu_depth, driver_calls, prepare_calls;
static const u8 destination[6] = {2, 0, 0, 0, 0, 1};
static const u8 origin[6] = {2, 0, 0, 0, 0, 2};
static inline void ether_addr_copy(u8 *to, const u8 *from) { memcpy(to, from, 6); }
static inline bool ether_addr_equal(const u8 *a, const u8 *b) { return !memcmp(a, b, 6); }
static inline bool is_valid_ether_addr(const u8 *a) {
    static const u8 zero[6]; return !(a[0] & 1) && memcmp(a, zero, 6);
}
static inline void rcu_read_lock(void) { assert(!rcu_depth); rcu_depth++; }
static inline void rcu_read_unlock(void) { assert(rcu_depth == 1); rcu_depth--; }
static inline struct ethhdr *eth_hdr(const struct sk_buff *skb) { return (struct ethhdr *)&skb->eth; }
static inline bool netif_is_bridge_port(const struct net_device *dev) { return dev && dev->bridge_port; }
static inline bool skb_mac_header_was_set(const struct sk_buff *skb) { return true; }
static inline const unsigned char *skb_mac_header(const struct sk_buff *skb) {
    return (const unsigned char *)&skb->eth;
}
static inline const unsigned char *skb_tail_pointer(const struct sk_buff *skb) {
    return (const unsigned char *)(&skb->eth + 1);
}
static inline struct net_bridge_port *br_port_get_check_rcu(const struct net_device *dev) {
    if (dev == &ingress) return &port_in;
    if (dev == &wifi) return &port_out;
    return NULL;
}
static inline bool netif_running(const struct net_device *dev) { return true; }
static inline bool netif_carrier_ok(const struct net_device *dev) { return true; }
static inline bool br_vlan_enabled(const struct net_device *dev) { return vlan_enabled; }
static inline bool br_mst_is_enabled(const struct net_bridge_port *p) { return false; }
static inline bool skb_vlan_tag_present(const struct sk_buff *skb) { return skb->vlan_tagged; }
static inline bool eth_type_vlan(__be16 proto) { return proto == 0x8100 || proto == 0x88a8; }
static inline bool test_bit(int nr, const volatile unsigned long *addr) {
    return ((*addr >> nr) & 1UL) != 0;
}
static inline struct net_bridge_fdb_entry *br_fdb_find_rcu(struct net_bridge *br,
        const unsigned char *addr, u16 vid) {
    if (ether_addr_equal(addr, origin)) return &fdb_src;
    if (ether_addr_equal(addr, destination)) return &fdb_dst;
    return NULL;
}
static struct net_device_path *dev_fwd_path(struct net_device_path_stack *stack) {
    int k = stack->num_paths++;
    return k < NET_DEVICE_PATH_STACK_MAX ? &stack->path[k] : NULL;
}
'''

DEVICE_STUBS = r'''
    /* Driver-specific discovery is permitted only for the hardware lookup. */
    driver_calls++;
    path->type = DEV_PATH_MTK_WDMA; path->dev = ctx->dev;
    path->mtk_wdma.wdma_idx = 1; path->mtk_wdma.bss = 3; path->mtk_wdma.wcid = 42;
    ctx->dev = NULL;
    return 0;
}
static int bridge_path(struct net_device_path_ctx *ctx, struct net_device_path *path) {
    assert(rcu_depth == 1 && ctx->dev == &bridge);
    assert(!memcmp(ctx->daddr, destination, 6));
    if (path_error) return -ENOENT;
    path->type = DEV_PATH_BRIDGE; path->dev = ctx->dev;
    ctx->dev = selected; return 0;
}
static const struct net_device_ops bridge_ops = {bridge_path};
static const struct net_device_ops wifi_ops = {wifi_path};
static const struct net_device_ops wired_ops = {0};
'''

PREPARE_BRIDGE_HELPER = r'''
static int airoha_ppe_foe_entry_prepare(struct airoha_eth *eth,
        struct airoha_foe_entry *hwe, struct net_device *netdev,
        int type, struct airoha_flow_data *data, int l4proto, u8 fc_port) {
    assert(!memcmp(data->eth.h_dest, destination, 6));
    assert(!memcmp(data->eth.h_source, origin, 6));
    assert(type == PPE_PKT_TYPE_BRIDGE);
    if (netdev) {
        struct airoha_wdma_info info = {};
        if (!airoha_ppe_get_wdma_info(netdev, data->eth.h_dest, &info,
                                      type == PPE_PKT_TYPE_BRIDGE))
            assert(info.idx == 1 && info.bss == 3 && info.wcid == 42);
    }
    prepare_calls++;
    return 0;
}
'''

MAIN = r'''
int main(int argc, char **argv) {
    struct airoha_eth eth = {};
    struct airoha_ppe ppe = {.eth = &eth};
    struct airoha_foe_entry hwe = {};
    struct airoha_wdma_info wdma = {};
    struct sk_buff skb = {.dev = &ingress, .eth = {.h_proto = 0x0800}};
    assert(argc == 2);
    bridge.netdev_ops = &bridge_ops; wifi.netdev_ops = &wifi_ops;
    wired.netdev_ops = &wired_ops; selected = &wifi;
    memcpy(skb.eth.h_dest, destination, 6); memcpy(skb.eth.h_source, origin, 6);
    if (!strcmp(argv[1], "direct-wdma")) {
        assert(!airoha_ppe_get_wdma_info(&wifi, destination, &wdma, true));
        assert(wdma.idx == 1 && wdma.bss == 3 && wdma.wcid == 42);
        assert(driver_calls == 1 && !prepare_calls);
    } else if (!strcmp(argv[1], "indirect-wdma")) {
        assert(!airoha_ppe_get_wdma_info(&bridge, destination, &wdma, false));
        assert(wdma.idx == 1 && wdma.bss == 3 && wdma.wcid == 42);
        assert(airoha_ppe_get_wdma_info(&bridge, destination, &wdma, true) == -EINVAL);
        assert(driver_calls == 2 && !prepare_calls);
    } else if (!strcmp(argv[1], "hardware-not-wifi")) {
        assert(airoha_ppe_get_wdma_info(&wired, destination, &wdma, false) == -EINVAL);
        assert(!driver_calls && !prepare_calls);
    } else if (!strcmp(argv[1], "path-error")) {
        path_error = true;
        assert(airoha_ppe_get_wdma_info(&bridge, destination, &wdma, false) < 0);
        assert(!driver_calls && !prepare_calls);
    } else if (!strcmp(argv[1], "prepare-bridge-wifi")) {
        assert(airoha_ppe_prepare_bridge(&ppe, &skb, &wifi, &hwe));
        assert(driver_calls == 1 && prepare_calls == 1);
    } else if (!strcmp(argv[1], "prepare-bridge-wired")) {
        assert(airoha_ppe_prepare_bridge(&ppe, &skb, &wired, &hwe));
        assert(!driver_calls && prepare_calls == 1);
    } else if (!strcmp(argv[1], "fdb-bridge-egress")) {
        assert(br_port_get_fdb_dst(&ingress, &skb) == &wifi);
    } else if (!strcmp(argv[1], "fdb-local-reject")) {
        fdb_dst.flags = (1UL << BR_FDB_LOCAL);
        assert(!br_port_get_fdb_dst(&ingress, &skb));
        fdb_dst.flags = 0;
        memcpy(skb.eth.h_dest, ingress.dev_addr, 6);
        assert(!br_port_get_fdb_dst(&ingress, &skb));
    } else if (!strcmp(argv[1], "fdb-vlan-reject")) {
        skb.vlan_tagged = true;
        assert(!br_port_get_fdb_dst(&ingress, &skb));
        skb.vlan_tagged = false;
        skb.eth.h_proto = 0x8100;
        assert(!br_port_get_fdb_dst(&ingress, &skb));
        skb.eth.h_proto = 0x0800;
        vlan_enabled = true;
        assert(!br_port_get_fdb_dst(&ingress, &skb));
    } else if (!strcmp(argv[1], "fdb-isolated-reject")) {
        port_in.flags = BR_ISOLATED;
        port_out.flags = BR_ISOLATED;
        assert(!br_port_get_fdb_dst(&ingress, &skb));
    } else if (!strcmp(argv[1], "fdb-not-forwarding")) {
        port_out.state = BR_STATE_BLOCKING;
        assert(!br_port_get_fdb_dst(&ingress, &skb));
    } else {
        return 1;
    }
    assert(!rcu_depth);
    return 0;
}
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kernel", type=Path, help="Prepared Linux source directory")
    args = parser.parse_args()
    core = (args.kernel / "net/core/dev.c").read_text()
    ppe = (args.kernel / "drivers/net/ethernet/airoha/airoha_ppe.c").read_text()
    # Guard against losing 9999-47 PPE flow-stats ownership and locking checks.
    for marker in (
        "static bool airoha_ppe_foe_flow_stats_update(",
        "ppe->foe_owner[iter->hash] != iter",
        "ppe->foe_owner[e->hash] != e",
        "airoha_ppe_foe_flow_entry_update(ppe, e, f)",
    ):
        if marker not in ppe:
            raise RuntimeError(f"Missing 9999-47 PPE guard in airoha_ppe.c: {marker}")
    bridge = (args.kernel / "net/bridge/br_device.c").read_text()
    iface = (args.kernel / "net/mac80211/iface.c").read_text()
    wifi = function(iface, "ieee80211_netdev_fill_forward_path")
    # Compile the real upstream early-return branch, before driver-specific lookup.
    branch = wifi[wifi.index("\tif (ctx->ieee80211)"):wifi.index("\n\tsdata =")]
    code = (STUBS + function(core, "dev_fill_forward_path") +
            "static int wifi_path(struct net_device_path_ctx *ctx, "
            "struct net_device_path *path) {\n" + branch + DEVICE_STUBS +
            function(ppe, "airoha_ppe_get_wdma_info") +
            PREPARE_BRIDGE_HELPER +
            function(ppe, "airoha_ppe_prepare_bridge") +
            function(bridge, "br_port_get_fdb_dst") + MAIN)
    cases = [
        "direct-wdma", "indirect-wdma", "hardware-not-wifi", "path-error",
        "prepare-bridge-wifi", "prepare-bridge-wired", "fdb-bridge-egress",
        "fdb-local-reject", "fdb-vlan-reject", "fdb-isolated-reject",
        "fdb-not-forwarding",
    ]
    with tempfile.TemporaryDirectory(prefix="xr1710g-forward-path-") as tmp:
        source, binary = Path(tmp) / "test.c", Path(tmp) / "test"
        source.write_text(code)
        subprocess.run([os.environ.get("HOSTCC", "cc"), "-std=gnu11", "-O0",
                        "-Wall", "-Werror", str(source), "-o", str(binary)], check=True)
        for case in cases:
            result = subprocess.run([str(binary), case], capture_output=True,
                                    text=True, timeout=3)
            print(f"{'PASS' if not result.returncode else 'FAIL'} {case}", flush=True)
            if result.returncode:
                raise RuntimeError(result.stderr.strip())


if __name__ == "__main__":
    main()
