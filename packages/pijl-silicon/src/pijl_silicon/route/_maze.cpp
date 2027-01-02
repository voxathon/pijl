// Native core of grid._route_access_search: the A* loop and its clearance
// predicates, for the hard (non-negotiated, uncached) search only.
//
// This is a line-by-line port of the Python search in grid.py.  It must
// return exactly what the Python loop returns: the same pops in the same
// order, the same costs, the same parent chain and the same per-vertex prior
// via pads.  The Python side (_native.py) decides when a call is eligible and
// falls back to the Python loop otherwise; the bend repair and via master
// choice after a target is popped stay in Python.
//
// Build: g++ -O2 -std=c++17 -shared -fPIC -ffp-contract=off (see _native.py).
// No -ffast-math and no FMA contraction: costs are compared exactly.

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <queue>
#include <unordered_map>
#include <vector>

namespace {

typedef int64_t i64;

struct Box {
    double x0, y0, x1, y1;
};

inline bool overlap(const Box& a, const Box& b) {
    return std::max(a.x0, b.x0) < std::min(a.x1, b.x1) &&
           std::max(a.y0, b.y0) < std::min(a.y1, b.y1);
}

inline bool same_box(const Box& a, const Box& b) {
    return a.x0 == b.x0 && a.y0 == b.y0 && a.x1 == b.x1 && a.y1 == b.y1;
}

inline uint64_t mix(uint64_t h, uint64_t v) {
    v *= 0x9E3779B97F4A7C15ULL;
    v ^= v >> 29;
    h ^= v + 0x9E3779B97F4A7C15ULL + (h << 6) + (h >> 2);
    return h;
}

inline uint64_t dbits(double d) {
    uint64_t u;
    std::memcpy(&u, &d, sizeof u);
    return u;
}


// Open-addressing hash map (linear probing).  The search makes hundreds of
// thousands of lookups per call and frees everything at the end; node-based
// std::unordered_map spent more time allocating and freeing than searching.
template <class K, class V, class H, class E = std::equal_to<K>>
struct FlatMap {
    struct Slot { K key; V val; bool used; };
    std::vector<Slot> slots;
    size_t count = 0, mask = 0;
    H hash;
    E eq;
    FlatMap() { rehash(16); }
    void rehash(size_t n) {
        std::vector<Slot> old;
        old.swap(slots);
        slots.assign(n, Slot{K(), V(), false});
        mask = n - 1;
        count = 0;
        for (Slot& sl : old)
            if (sl.used) insert(sl.key, sl.val);
    }
    void reserve(size_t n) {
        size_t want = 16;
        while (want < 2 * n) want <<= 1;
        if (want > slots.size()) rehash(want);
    }
    V* find(const K& k) {
        size_t i = hash(k) & mask;
        while (slots[i].used) {
            if (eq(slots[i].key, k)) return &slots[i].val;
            i = (i + 1) & mask;
        }
        return nullptr;
    }
    const V* find(const K& k) const { return const_cast<FlatMap*>(this)->find(k); }
    V& insert(const K& k, const V& v) {
        if (2 * (count + 1) > slots.size()) rehash(slots.size() * 2);
        size_t i = hash(k) & mask;
        while (slots[i].used) {
            if (eq(slots[i].key, k)) { slots[i].val = v; return slots[i].val; }
            i = (i + 1) & mask;
        }
        slots[i] = Slot{k, v, true};
        count++;
        return slots[i].val;
    }
};

struct I64Hash {
    size_t operator()(i64 v) const { return (size_t)mix(0x1234567ULL, (uint64_t)v); }
};

// --------------------------------------------------------------------------
// Blockers of one layer: raw boxes (exact predicate), int64-truncated boxes
// (the candidate window, as _ObstacleIndex), in _ObstacleIndex order.
// --------------------------------------------------------------------------
struct LayerItems {
    int n = 0;
    const double* raw = nullptr;     // n*4
    const i64* tr = nullptr;         // n*4
    const uint8_t* skip = nullptr;   // owner is not None and owner == net
    const uint8_t* priced = nullptr; // soft and soft_costs given
    const double* cost = nullptr;    // soft_costs.get((layer, raw), 0)
    // uniform bucket grid over truncated boxes
    double cell = 1;
    i64 gx0 = 0, gy0 = 0;
    i64 gnx = 0, gny = 0;
    std::vector<int> start, items, huge;
    // Items too big for the fine grid (long wires and straps) go into a
    // coarse grid 16x the cell, and only what is too big for that too into
    // ``huge``.  A plain list of every long wire was scanned on every query
    // (most of a negotiated RV32E search).
    double ccell = 1;
    i64 cnx = 0, cny = 0;
    std::vector<int> cstart, citems;
    mutable std::vector<int> stamp;
    mutable int epoch = 0;

    void build() {
        if (n == 0) return;
        std::vector<i64> sizes(n);
        i64 bx0 = tr[0], by0 = tr[1], bx1 = tr[2], by1 = tr[3];
        for (int i = 0; i < n; ++i) {
            const i64* b = tr + 4 * i;
            sizes[i] = std::max(b[2] - b[0], b[3] - b[1]);
            bx0 = std::min(bx0, b[0]); by0 = std::min(by0, b[1]);
            bx1 = std::max(bx1, b[2]); by1 = std::max(by1, b[3]);
        }
        std::nth_element(sizes.begin(), sizes.begin() + n / 2, sizes.end());
        i64 c = std::max<i64>(1, sizes[n / 2]) * 2;
        // keep the grid no larger than ~4 cells per item
        while (true) {
            i64 nx = (bx1 - bx0) / c + 1, ny = (by1 - by0) / c + 1;
            if (nx * ny <= 4LL * n + 1024) { gnx = nx; gny = ny; break; }
            c *= 2;
        }
        cell = (double)c;
        gx0 = bx0; gy0 = by0;
        std::vector<int> counts(gnx * gny + 1, 0);
        std::vector<char> is_huge(n, 0);
        for (int i = 0; i < n; ++i) {
            const i64* b = tr + 4 * i;
            i64 cx0 = (b[0] - gx0) / c, cx1 = (b[2] - gx0) / c;
            i64 cy0 = (b[1] - gy0) / c, cy1 = (b[3] - gy0) / c;
            if ((cx1 - cx0 + 1) * (cy1 - cy0 + 1) > 64) { is_huge[i] = 1; huge.push_back(i); continue; }
            for (i64 x = cx0; x <= cx1; ++x)
                for (i64 y = cy0; y <= cy1; ++y) counts[x * gny + y + 1]++;
        }
        {
            // coarse grid for the items too big for the fine one
            i64 cc = c * 16;
            cnx = (bx1 - bx0) / cc + 1; cny = (by1 - by0) / cc + 1;
            ccell = (double)cc;
            std::vector<int> big;
            big.swap(huge);
            std::vector<int> ccounts(cnx * cny + 1, 0);
            std::vector<char> coarse(n, 0);
            for (int i : big) {
                const i64* b = tr + 4 * i;
                i64 x0 = (b[0] - gx0) / cc, x1 = (b[2] - gx0) / cc;
                i64 y0 = (b[1] - gy0) / cc, y1 = (b[3] - gy0) / cc;
                if ((x1 - x0 + 1) * (y1 - y0 + 1) > 64) { huge.push_back(i); continue; }
                coarse[i] = 1;
                for (i64 x = x0; x <= x1; ++x)
                    for (i64 y = y0; y <= y1; ++y) ccounts[x * cny + y + 1]++;
            }
            for (size_t k = 1; k < ccounts.size(); ++k) ccounts[k] += ccounts[k - 1];
            cstart = ccounts;
            citems.assign(ccounts.back(), 0);
            std::vector<int> cfill(ccounts.begin(), ccounts.end() - 1);
            for (int i : big) {
                if (!coarse[i]) continue;
                const i64* b = tr + 4 * i;
                i64 x0 = (b[0] - gx0) / cc, x1 = (b[2] - gx0) / cc;
                i64 y0 = (b[1] - gy0) / cc, y1 = (b[3] - gy0) / cc;
                for (i64 x = x0; x <= x1; ++x)
                    for (i64 y = y0; y <= y1; ++y) citems[cfill[x * cny + y]++] = i;
            }
        }
        for (size_t k = 1; k < counts.size(); ++k) counts[k] += counts[k - 1];
        start = counts;
        items.assign(counts.back(), 0);
        std::vector<int> fill(counts.begin(), counts.end() - 1);
        for (int i = 0; i < n; ++i) {
            if (is_huge[i]) continue;
            const i64* b = tr + 4 * i;
            i64 cx0 = (b[0] - gx0) / c, cx1 = (b[2] - gx0) / c;
            i64 cy0 = (b[1] - gy0) / c, cy1 = (b[3] - gy0) / c;
            for (i64 x = cx0; x <= cx1; ++x)
                for (i64 y = cy0; y <= cy1; ++y) items[fill[x * gny + y]++] = i;
        }
        stamp.assign(n, 0);
    }

    // Every item with tx0 < hi, tx1 > lo, ty0 < yhi, ty1 > ylo, in order.
    void query(double lo, double hi, double ylo, double yhi, std::vector<int>& out) const {
        out.clear();
        if (n == 0) return;
        if (++epoch == 0x7fffffff) { std::fill(stamp.begin(), stamp.end(), 0); epoch = 1; }
        auto keep = [&](int i) {
            const i64* b = tr + 4 * i;
            if ((double)b[0] < hi && (double)b[2] > lo && (double)b[1] < yhi && (double)b[3] > ylo)
                out.push_back(i);
        };
        for (int i : huge) keep(i);
        if (!citems.empty()) {
            i64 x0 = (i64)std::floor((lo - (double)gx0) / ccell), x1 = (i64)std::floor((hi - (double)gx0) / ccell);
            i64 y0 = (i64)std::floor((ylo - (double)gy0) / ccell), y1 = (i64)std::floor((yhi - (double)gy0) / ccell);
            x0 = std::max<i64>(x0, 0); y0 = std::max<i64>(y0, 0);
            x1 = std::min<i64>(x1, cnx - 1); y1 = std::min<i64>(y1, cny - 1);
            for (i64 x = x0; x <= x1; ++x)
                for (i64 y = y0; y <= y1; ++y) {
                    i64 id = x * cny + y;
                    for (int k = cstart[id]; k < cstart[id + 1]; ++k) {
                        int i = citems[k];
                        if (stamp[i] == epoch) continue;
                        stamp[i] = epoch;
                        keep(i);
                    }
                }
        }
        i64 cx0 = (i64)std::floor((lo - (double)gx0) / cell), cx1 = (i64)std::floor((hi - (double)gx0) / cell);
        i64 cy0 = (i64)std::floor((ylo - (double)gy0) / cell), cy1 = (i64)std::floor((yhi - (double)gy0) / cell);
        cx0 = std::max<i64>(cx0, 0); cy0 = std::max<i64>(cy0, 0);
        cx1 = std::min<i64>(cx1, gnx - 1); cy1 = std::min<i64>(cy1, gny - 1);
        for (i64 x = cx0; x <= cx1; ++x)
            for (i64 y = cy0; y <= cy1; ++y) {
                i64 cell_id = x * gny + y;
                for (int k = start[cell_id]; k < start[cell_id + 1]; ++k) {
                    int i = items[k];
                    if (stamp[i] == epoch) continue;
                    stamp[i] = epoch;
                    keep(i);
                }
            }
        std::sort(out.begin(), out.end());
    }
};

// Persistent (shared-tail) lists for path_vias and fragile pads.
struct PadNode {
    int layer;
    Box box;
    double cy0, cy1;  // fragile only
    int next;
};

struct Model {
    std::vector<int> pad_layer;       // routing-layer rectangles, in order
    std::vector<i64> pad_off;         // 4 per pad (rounded DBU offsets)
    std::vector<uint8_t> pad_tall;
    bool has_cut = false;
    i64 cut_y0 = 0, cut_y1 = 0;
    bool tall_master = false;
};

// own boxes live in Search::own_pool[own_at, own_at + own_n)
struct Static {
    bool ok;
    double penalty;
    int own_at, own_n;
};

struct StaticKey {
    int layer;
    double g[4];
    i64 ta, tb;
    bool operator==(const StaticKey& o) const {
        return layer == o.layer && ta == o.ta && tb == o.tb && g[0] == o.g[0] && g[1] == o.g[1] &&
               g[2] == o.g[2] && g[3] == o.g[3];
    }
};
struct StaticKeyHash {
    size_t operator()(const StaticKey& k) const {
        uint64_t h = (uint64_t)k.layer;
        for (double v : k.g) h = mix(h, dbits(v));
        h = mix(h, (uint64_t)k.ta);
        h = mix(h, (uint64_t)k.tb);
        return (size_t)h;
    }
};

struct PairHash {
    size_t operator()(const std::pair<i64, i64>& p) const {
        return (size_t)mix(mix(0, (uint64_t)p.first), (uint64_t)p.second);
    }
};

struct VState {
    double cost;
    i64 parent;  // vertex key, -1 = None
    int pv;      // path_vias head
    int fr;      // fragile head
    bool seen;
};

struct QEntry {
    double f, h;
    i64 serial;
    i64 layer, x, y;
    i64 key;
};
// Python's heap order: (f, h, serial, (layer, x, y)).  The vertex tuple only
// breaks ties between the serial-0 sources.
struct QGreater {
    bool operator()(const QEntry& a, const QEntry& b) const {
        if (a.f != b.f) return a.f > b.f;
        if (a.h != b.h) return a.h > b.h;
        if (a.serial != b.serial) return a.serial > b.serial;
        if (a.layer != b.layer) return a.layer > b.layer;
        if (a.x != b.x) return a.x > b.x;
        return a.y > b.y;
    }
};

enum { FOUND = 1, EXHAUSTED = 2, BUDGET = 3 };

struct Search {
    // header
    int nl;
    i64 nx, ny;
    i64 lo_x, lo_y, hi_x, hi_y;
    int edge_mode;  // 0: edge_runs True, 1: "ban", 2: price
    i64 max_exp;    // -1: None
    double wrong_way;
    double edge_price_pitches;
    // coordinates
    const i64* xs;
    const i64* ys;
    FlatMap<i64, i64, I64Hash> xi, yi;
    // layers
    std::vector<uint8_t> horizontal;
    std::vector<double> half;
    std::vector<i64> clear, via_cost, pitch_dbu, step, base;
    // points
    std::vector<i64> starts, targets, anchors, terms;  // (layer, x, y) triples
    FlatMap<i64, int, I64Hash> target_set;
    // blockers
    std::vector<LayerItems> layer_items;
    // access rectangles
    int n_access;
    const i64* access_layer;
    const double* access_rect;
    // vias
    std::vector<Model> models;
    std::vector<int> pair_default;            // per lower layer
    std::vector<std::vector<int>> pair_masters;
    std::vector<double> pair_variant_extra;
    // region
    std::vector<i64> region_boxes;
    bool has_corridor = false;
    i64 cg_x0, cg_y0, cg_gx, cg_gy, cg_nx, cg_ny;
    const uint8_t* cg_cells = nullptr;
    bool has_region = false;

    // state
    std::vector<PadNode> nodes;
    std::vector<VState> states;
    FlatMap<i64, int, I64Hash> state_of;
    FlatMap<StaticKey, int, StaticKeyHash> static_memo;
    std::vector<Static> statics;
    std::vector<Box> own_pool;
    std::vector<Box> own_tmp, parts_tmp, parts_prior;
    FlatMap<std::pair<i64, i64>, std::pair<bool, double>, PairHash> edge_memo;
    std::unordered_map<i64, std::vector<int>> terminal_memo;
    std::vector<int> scratch;
    // result
    int status = 0;
    std::vector<i64> chain;
    i64 expansions_done = 0;
    double goal_cost = 0;

    i64 key(i64 layer, i64 ix, i64 iy) const { return (layer * ny + iy) * nx + ix; }
    void unkey(i64 k, i64& layer, i64& x, i64& y) const {
        i64 ix = k % nx;
        i64 rest = k / nx;
        i64 iy = rest % ny;
        layer = rest / ny;
        x = xs[ix];
        y = ys[iy];
    }

    bool region_contains(i64 x, i64 y) const {
        for (size_t i = 0; i < region_boxes.size(); i += 4) {
            if (!(region_boxes[i] <= x && x <= region_boxes[i + 2] && region_boxes[i + 1] <= y &&
                  y <= region_boxes[i + 3]))
                return false;
        }
        if (has_corridor) {
            // GCellGrid.cell: floor division, clamped
            i64 ix = x - cg_x0, iy = y - cg_y0;
            ix = ix >= 0 ? ix / cg_gx : -((-ix + cg_gx - 1) / cg_gx);
            iy = iy >= 0 ? iy / cg_gy : -((-iy + cg_gy - 1) / cg_gy);
            ix = std::min(cg_nx - 1, std::max<i64>(0, ix));
            iy = std::min(cg_ny - 1, std::max<i64>(0, iy));
            return cg_cells[ix * cg_ny + iy] != 0;
        }
        return true;
    }

    const std::vector<int>& terminal_rects(i64 layer, i64 x, i64 y, i64 k) {
        auto it = terminal_memo.find(k);
        if (it != terminal_memo.end()) return it->second;
        std::vector<int> out;
        for (int i = 0; i < n_access; ++i) {
            if (access_layer[i] != layer) continue;
            const double* r = access_rect + 4 * i;
            if (r[0] <= (double)x && (double)x <= r[2] && r[1] <= (double)y && (double)y <= r[3])
                out.push_back(i);
        }
        return terminal_memo.emplace(k, std::move(out)).first->second;
    }

    Box access_box(int i) const {
        const double* r = access_rect + 4 * i;
        return Box{r[0], r[1], r[2], r[3]};
    }

    static void unexempt_parts(const Box& g, const std::vector<Box>& own, std::vector<Box>& parts) {
        parts.clear();
        if (own.empty()) { parts.push_back(g); return; }
        std::vector<double> xc{g.x0, g.x1}, yc{g.y0, g.y1};
        for (const Box& r : own) {
            if (g.x0 < r.x0 && r.x0 < g.x1) xc.push_back(r.x0);
            if (g.x0 < r.x1 && r.x1 < g.x1) xc.push_back(r.x1);
            if (g.y0 < r.y0 && r.y0 < g.y1) yc.push_back(r.y0);
            if (g.y0 < r.y1 && r.y1 < g.y1) yc.push_back(r.y1);
        }
        std::sort(xc.begin(), xc.end()); xc.erase(std::unique(xc.begin(), xc.end()), xc.end());
        std::sort(yc.begin(), yc.end()); yc.erase(std::unique(yc.begin(), yc.end()), yc.end());
        for (size_t i = 0; i + 1 < xc.size(); ++i)
            for (size_t j = 0; j + 1 < yc.size(); ++j) {
                double mx = (xc[i] + xc[i + 1]) / 2, my = (yc[j] + yc[j + 1]) / 2;
                bool inside = false;
                for (const Box& r : own)
                    if (r.x0 < mx && mx < r.x1 && r.y0 < my && my < r.y1) { inside = true; break; }
                if (!inside) parts.push_back(Box{xc[i], yc[j], xc[i + 1], yc[j + 1]});
            }
    }

    // _clear_static: (ok, own, penalty) for geometry with terminals ta/tb
    // (vertex keys on this layer, or -1).
    const Static& clear_static(int layer, const Box& g, i64 ta, i64 tb) {
        StaticKey sk{layer, {g.x0, g.y0, g.x1, g.y1}, ta, tb};
        if (const int* found = static_memo.find(sk)) return statics[*found];
        Static res{true, 0.0, 0, 0};
        // terminal rectangles (a then b), then own = those overlapping g
        std::vector<Box>& own = own_tmp;
        own.clear();
        for (i64 t : {ta, tb}) {
            if (t < 0) continue;
            i64 tl, tx, ty;
            unkey(t, tl, tx, ty);
            for (int i : terminal_rects(tl, tx, ty, t)) {
                Box r = access_box(i);
                if (overlap(g, r)) own.push_back(r);
            }
        }
        std::vector<Box>& parts = parts_tmp;
        unexempt_parts(g, own, parts);
        double c = (double)clear[layer];
        const LayerItems& li = layer_items[layer];
        for (const Box& part : parts) {
            li.query(part.x0 - c, part.x1 + c, part.y0 - c, part.y1 + c, scratch);
            for (int i : scratch) {
                const double* rw = li.raw + 4 * i;
                Box raw{rw[0], rw[1], rw[2], rw[3]};
                if (part.y0 >= raw.y1 + c || raw.y0 - c >= part.y1) continue;
                if (li.skip[i]) continue;
                bool exempt = false;
                for (const Box& ob : own)
                    if (same_box(raw, ob)) { exempt = true; break; }
                if (exempt && overlap(raw, g)) continue;
                Box other{raw.x0 - c, raw.y0 - c, raw.x1 + c, raw.y1 + c};
                if (overlap(part, other)) {
                    if (li.priced[i]) { res.penalty += li.cost[i]; continue; }
                    res.ok = false;
                    break;
                }
            }
            if (!res.ok) break;
        }
        if (!res.ok) {
            res.penalty = 0;
        } else {
            res.own_at = (int)own_pool.size();
            res.own_n = (int)own.size();
            own_pool.insert(own_pool.end(), own.begin(), own.end());
        }
        int idx = (int)statics.size();
        statics.push_back(res);
        static_memo.insert(sk, idx);
        return statics[idx];
    }

    // clear_on_layer: penalty, or false when blocked
    bool clear_on_layer(int layer, const Box& g, i64 ta, i64 tb, int prior, double& penalty) {
        const Static st = clear_static(layer, g, ta, tb);
        if (!st.ok) return false;
        penalty = st.penalty;
        if (prior < 0) return true;
        std::vector<Box> own(own_pool.begin() + st.own_at, own_pool.begin() + st.own_at + st.own_n);
        std::vector<Box>& parts = parts_prior;
        bool parts_ready = false;
        double c = (double)clear[layer];
        for (int n = prior; n >= 0; n = nodes[n].next) {
            const PadNode& pn = nodes[n];
            if (pn.layer != layer) continue;
            if (!parts_ready) { unexempt_parts(g, own, parts); parts_ready = true; }
            Box other{pn.box.x0 - c, pn.box.y0 - c, pn.box.x1 + c, pn.box.y1 + c};
            bool skip = false;
            for (const Box& ob : own)
                if (same_box(pn.box, ob) && overlap(pn.box, g)) { skip = true; break; }
            if (skip) continue;
            // grid.py: a stacked via's pad on the shared layer is the very
            // pad the path's via below (or above) already put here.
            if (same_box(pn.box, g)) continue;
            for (const Box& part : parts)
                if (overlap(part, other)) return false;
        }
        return true;
    }

    Box wire_box(i64 al, i64 ax, i64 ay, i64 bl, i64 bx, i64 by) const {
        double h = half[al];
        Box w{(double)std::min(ax, bx) - h, (double)std::min(ay, by) - h,
              (double)std::max(ax, bx) + h, (double)std::max(ay, by) + h};
        const i64 term[2][3] = {{al, ax, ay}, {bl, bx, by}};
        for (const auto& t : term) {
            if (t[0] != al) continue;
            if (t[1] == lo_x) w.x0 = std::max(w.x0, (double)lo_x);
            if (t[1] == hi_x) w.x1 = std::min(w.x1, (double)hi_x);
            if (t[2] == lo_y) w.y0 = std::max(w.y0, (double)lo_y);
            if (t[2] == hi_y) w.y1 = std::min(w.y1, (double)hi_y);
        }
        return w;
    }

    bool edge_clear(i64 pk, i64 l, i64 px, i64 py, i64 qk, i64 qx, i64 qy, double& penalty) {
        std::pair<i64, i64> ek = pk < qk ? std::make_pair(pk, qk) : std::make_pair(qk, pk);
        if (const auto* found = edge_memo.find(ek)) { penalty = found->second; return found->first; }
        bool ok;
        double pen = 0;
        Box g = wire_box(l, px, py, l, qx, qy);
        ok = clear_on_layer((int)l, g, pk, qk, -1, pen);
        if (ok && edge_mode != 0 &&
            ((px == qx && (px == lo_x || px == hi_x) && py != qy) ||
             (py == qy && (py == lo_y || py == hi_y) && px != qx))) {
            double h = half[l];
            Box full{(double)std::min(px, qx) - h, (double)std::min(py, qy) - h,
                     (double)std::max(px, qx) + h, (double)std::max(py, qy) + h};
            bool inside = false;
            for (int i = 0; i < n_access && !inside; ++i) {
                if (access_layer[i] != l) continue;
                const double* r = access_rect + 4 * i;
                if (r[0] <= full.x0 && r[1] <= full.y0 && full.x1 <= r[2] && full.y1 <= r[3]) inside = true;
            }
            if (!inside) {
                if (edge_mode == 1) ok = false;
                else pen += edge_price_pitches * (double)pitch_dbu[l];
            }
        }
        if (!ok) pen = 0;
        edge_memo.insert(ek, std::make_pair(ok, pen));
        penalty = pen;
        return ok;
    }

    // via_model_clear(model, a=(al, x, y), b=(bl, x, y), prior)
    // grid.py pin_landing: an off-track via only at one of this search's
    // own access points, with every pad on that layer on an access rectangle.
    bool offgrid_pins = false;  // PIJL_OFFGRID_PIN_VIAS
    bool pin_landing(int m, i64 l, i64 x, i64 y) const {
        if (!offgrid_pins) return false;
        bool found = false;
        for (size_t i = 0; i + 2 < starts.size() && !found; i += 3)
            found = starts[i] == l && starts[i + 1] == x && starts[i + 2] == y;
        for (size_t i = 0; i + 2 < targets.size() && !found; i += 3)
            found = targets[i] == l && targets[i + 1] == x && targets[i + 2] == y;
        if (!found) return false;
        const Model& mo = models[m];
        bool any_pad = false;
        for (size_t k = 0; k < mo.pad_layer.size(); ++k) {
            if (mo.pad_layer[k] != l) continue;
            any_pad = true;
            const i64* o = &mo.pad_off[4 * k];
            double gx0 = (double)(x + o[0]), gy0 = (double)(y + o[1]);
            double gx1 = (double)(x + o[2]), gy1 = (double)(y + o[3]);
            bool inside = false;
            for (int i = 0; i < n_access && !inside; ++i) {
                if (access_layer[i] != l) continue;
                const double* r = access_rect + 4 * i;
                inside = r[0] <= gx0 && r[1] <= gy0 && gx1 <= r[2] && gy1 <= r[3];
            }
            if (!inside) return false;
        }
        return any_pad;
    }

    bool via_model_clear(int m, i64 ak, i64 al, i64 x, i64 y, i64 bk, i64 bl, int prior, double& penalty) {
        for (i64 l : {al, bl}) {
            i64 coordinate = horizontal[l] ? y : x;
            if ((coordinate - base[l]) % step[l] != 0 && !pin_landing(m, l, x, y)) return false;
        }
        const Model& mo = models[m];
        double total = 0;
        for (size_t k = 0; k < mo.pad_layer.size(); ++k) {
            int pl = mo.pad_layer[k];
            const i64* o = &mo.pad_off[4 * k];
            Box g{(double)(x + o[0]), (double)(y + o[1]), (double)(x + o[2]), (double)(y + o[3])};
            if (!((double)lo_x <= g.x0 && g.x0 < g.x1 && g.x1 <= (double)hi_x &&
                  (double)lo_y <= g.y0 && g.y0 < g.y1 && g.y1 <= (double)hi_y))
                return false;
            double pen = 0;
            if (!clear_on_layer(pl, g, al == pl ? ak : -1, bl == pl ? bk : -1, prior, pen)) return false;
            total += pen;
        }
        penalty = total;
        return true;
    }

    bool splits(int m, i64 x, i64 y, int wire_layer, const Box& wire) const {
        const Model& mo = models[m];
        if (!mo.has_cut) return false;
        double cy0 = (double)(y + mo.cut_y0), cy1 = (double)(y + mo.cut_y1);
        for (size_t k = 0; k < mo.pad_layer.size(); ++k) {
            if (mo.pad_layer[k] != wire_layer) continue;
            if (!mo.pad_tall[k]) continue;
            const i64* o = &mo.pad_off[4 * k];
            double px0 = (double)(x + o[0]), py0 = (double)(y + o[1]);
            double px1 = (double)(x + o[2]), py1 = (double)(y + o[3]);
            const Box& w = wire;
            if (w.x0 > px1 || w.x1 < px0 || w.y0 >= py1 || w.y1 <= py0) continue;
            if (w.x0 >= px0 && w.x1 <= px1) continue;
            for (double edge : {w.y0, w.y1})
                if ((py0 < edge && edge < cy0) || (cy1 < edge && edge < py1)) return true;
        }
        return false;
    }

    // via_choice: model index (or -1) and penalty
    int via_choice(i64 pk, i64 pl, i64 x, i64 y, i64 qk, i64 ql, int prior, bool has_wire,
                   const Box& wire, double& penalty) {
        i64 lower = std::min(pl, ql);
        int def = pair_default[lower];
        if (def < 0) return -1;
        const std::vector<int>& masters = pair_masters[lower];
        if (masters.size() == 1) {
            double pen;
            if (!via_model_clear(def, pk, pl, x, y, qk, ql, prior, pen)) return -1;
            penalty = pen;
            return def;
        }
        // grid.py via_choice: the cheapest master that fits, the default
        // (first) winning ties; a zero price cannot be beaten.
        int best = -1;
        double best_pen = 0;
        for (int m : masters) {
            if (m != def && has_wire && models[m].tall_master && splits(m, x, y, (int)pl, wire)) continue;
            double pen;
            if (!via_model_clear(m, pk, pl, x, y, qk, ql, prior, pen)) continue;
            if (m != def) pen += pair_variant_extra[lower];
            if (best < 0 || pen < best_pen) { best = m; best_pen = pen; }
            if (pen == 0) break;
        }
        if (best >= 0) penalty = best_pen;
        return best;
    }

    bool fragile_split(int head, i64 layer, const Box& w) const {
        for (int n = head; n >= 0; n = nodes[n].next) {
            const PadNode& pn = nodes[n];
            if (pn.layer != layer) continue;
            const Box& p = pn.box;
            if (w.x0 > p.x1 || w.x1 < p.x0 || w.y0 >= p.y1 || w.y1 <= p.y0) continue;
            if (w.x0 >= p.x0 && w.x1 <= p.x1) continue;
            for (double edge : {w.y0, w.y1})
                if ((p.y0 < edge && edge < pn.cy0) || (pn.cy1 < edge && edge < p.y1)) return true;
        }
        return false;
    }

    int push_via_geometry(int head, int m, i64 x, i64 y) {
        const Model& mo = models[m];
        for (size_t k = 0; k < mo.pad_layer.size(); ++k) {
            const i64* o = &mo.pad_off[4 * k];
            nodes.push_back(PadNode{mo.pad_layer[k],
                                    Box{(double)(x + o[0]), (double)(y + o[1]), (double)(x + o[2]),
                                        (double)(y + o[3])},
                                    0, 0, head});
            head = (int)nodes.size() - 1;
        }
        return head;
    }

    int push_tall_pads(int head, int m, i64 x, i64 y) {
        const Model& mo = models[m];
        if (!mo.has_cut) return head;
        double cy0 = (double)(y + mo.cut_y0), cy1 = (double)(y + mo.cut_y1);
        for (size_t k = 0; k < mo.pad_layer.size(); ++k) {
            if (!mo.pad_tall[k]) continue;
            const i64* o = &mo.pad_off[4 * k];
            nodes.push_back(PadNode{mo.pad_layer[k],
                                    Box{(double)(x + o[0]), (double)(y + o[1]), (double)(x + o[2]),
                                        (double)(y + o[3])},
                                    cy0, cy1, head});
            head = (int)nodes.size() - 1;
        }
        return head;
    }

    int state(i64 k) {
        if (const int* found = state_of.find(k)) return *found;
        int s = (int)states.size();
        states.push_back(VState{1e300, -1, -1, -1, false});
        state_of.insert(k, s);
        return s;
    }

    double heuristic(i64 ql, i64 qx, i64 qy, i64 layer) const {
        double best = 0;
        bool first = true;
        for (size_t i = 0; i < targets.size(); i += 3) {
            i64 v = std::llabs(qx - targets[i + 1]) + std::llabs(qy - targets[i + 2]) +
                    std::llabs(ql - targets[i]) * via_cost[layer];
            if (first || (double)v < best) { best = (double)v; first = false; }
        }
        return best;
    }

    void run() {
        i64 serial = 0;
        std::priority_queue<QEntry, std::vector<QEntry>, QGreater> queue;
        for (size_t i = 0; i < starts.size(); i += 3) {
            i64 k = key(starts[i], *xi.find(starts[i + 1]), *yi.find(starts[i + 2]));
            int s = state(k);
            states[s].cost = 0;
            states[s].parent = -1;
            states[s].pv = -1;
            queue.push(QEntry{0, 0, 0, starts[i], starts[i + 1], starts[i + 2], k});
        }
        for (size_t i = 0; i < targets.size(); i += 3)
            target_set.insert(key(targets[i], *xi.find(targets[i + 1]), *yi.find(targets[i + 2])), 1);
        i64 expansions = 0;
        struct Move { i64 l, x, y; };
        std::vector<Move> moves;
        while (!queue.empty()) {
            QEntry top = queue.top();
            queue.pop();
            int ps = state(top.key);
            if (states[ps].seen) continue;
            states[ps].seen = true;
            expansions++;
            expansions_done = expansions;
            if (max_exp >= 0 && expansions > max_exp) { status = BUDGET; return; }
            const i64 pk = top.key, layer = top.layer, x = top.x, y = top.y;
            if (target_set.find(pk)) {
                status = FOUND;
                goal_cost = states[ps].cost;
                for (i64 k = pk; k >= 0; k = states[*state_of.find(k)].parent) chain.push_back(k);
                return;
            }
            const i64 ix = *xi.find(x), iy = *yi.find(y);
            moves.clear();
            auto adj_y = [&](void) {
                if (iy - 1 >= 0) moves.push_back({layer, x, ys[iy - 1]});
                if (iy + 1 < ny) moves.push_back({layer, x, ys[iy + 1]});
            };
            auto adj_x = [&](void) {
                if (ix - 1 >= 0) moves.push_back({layer, xs[ix - 1], y});
                if (ix + 1 < nx) moves.push_back({layer, xs[ix + 1], y});
            };
            if (horizontal[layer]) {
                adj_y();
                if (ix - 1 >= 0 && xs[ix - 1] != x) moves.push_back({layer, xs[ix - 1], y});
                if (ix + 1 < nx && xs[ix + 1] != x) moves.push_back({layer, xs[ix + 1], y});
                for (size_t i = 0; i < anchors.size(); i += 3)
                    if (anchors[i + 1] != x) moves.push_back({layer, anchors[i + 1], y});
                for (size_t i = 0; i < terms.size(); i += 3)
                    if (terms[i + 1] != x) moves.push_back({layer, terms[i + 1], y});
                for (size_t i = 0; i < anchors.size(); i += 3)
                    if (anchors[i + 2] != y) moves.push_back({layer, x, anchors[i + 2]});
                for (size_t i = 0; i < terms.size(); i += 3)
                    if (terms[i + 2] != y) moves.push_back({layer, x, terms[i + 2]});
            } else {
                adj_x();
                if (iy - 1 >= 0 && ys[iy - 1] != y) moves.push_back({layer, x, ys[iy - 1]});
                if (iy + 1 < ny && ys[iy + 1] != y) moves.push_back({layer, x, ys[iy + 1]});
                for (size_t i = 0; i < anchors.size(); i += 3)
                    if (anchors[i + 2] != y) moves.push_back({layer, x, anchors[i + 2]});
                for (size_t i = 0; i < terms.size(); i += 3)
                    if (terms[i + 2] != y) moves.push_back({layer, x, terms[i + 2]});
                for (size_t i = 0; i < anchors.size(); i += 3)
                    if (anchors[i + 1] != x) moves.push_back({layer, anchors[i + 1], y});
                for (size_t i = 0; i < terms.size(); i += 3)
                    if (terms[i + 1] != x) moves.push_back({layer, terms[i + 1], y});
            }
            moves.push_back({layer - 1, x, y});
            moves.push_back({layer + 1, x, y});
            for (const Move& q : moves) {
                if (q.l < 0 || q.l >= nl) continue;
                const i64* qxi = xi.find(q.x);
                const i64* qyi = yi.find(q.y);
                if (!qxi || !qyi) continue;
                const i64 qk = key(q.l, *qxi, *qyi);
                if (has_region && !target_set.find(qk) && !region_contains(q.x, q.y)) continue;
                double extra;
                int via_model = -1;
                // the state vector may grow below: re-read p's state by index
                if (q.l == layer) {
                    if (states[ps].fr >= 0 &&
                        fragile_split(states[ps].fr, layer, wire_box(layer, x, y, q.l, q.x, q.y)))
                        continue;
                    double pen;
                    if (!edge_clear(pk, layer, x, y, qk, q.x, q.y, pen)) continue;
                    i64 dist = std::llabs(q.x - x) + std::llabs(q.y - y);
                    extra = (double)dist + pen;
                    if (wrong_way != 0 && ((q.y == y) != (horizontal[layer] != 0)))
                        extra += std::nearbyint(wrong_way * (double)dist);
                } else {
                    i64 before = states[ps].parent;
                    bool has_wire = false;
                    Box wire{0, 0, 0, 0};
                    if (before >= 0) {
                        i64 bl, bx, by;
                        unkey(before, bl, bx, by);
                        if (bl == layer && before != pk) {
                            has_wire = true;
                            wire = wire_box(bl, bx, by, layer, x, y);
                        }
                    }
                    double pen;
                    via_model = via_choice(pk, layer, x, y, qk, q.l, states[ps].pv, has_wire, wire, pen);
                    if (via_model < 0) continue;
                    extra = (double)via_cost[layer] + pen;
                }
                double nw = states[ps].cost + extra;
                int qs = state(qk);
                if (nw < states[qs].cost) {
                    int pv = states[ps].pv, fr = states[ps].fr;
                    states[qs].cost = nw;
                    states[qs].parent = pk;
                    if (q.l != layer) {
                        pv = push_via_geometry(pv, via_model, x, y);
                        if (via_model != pair_default[std::min(layer, q.l)])
                            fr = push_tall_pads(fr, via_model, x, y);
                    }
                    states[qs].pv = pv;
                    states[qs].fr = fr;
                    serial++;
                    double h = heuristic(q.l, q.x, q.y, layer);
                    queue.push(QEntry{nw + h, h, serial, q.l, q.x, q.y, qk});
                }
            }
        }
        status = EXHAUSTED;
    }
};

}  // namespace

extern "C" {

// hdr (int64): nl, nx, ny, lo_x, lo_y, hi_x, hi_y, edge_mode, max_exp,
//   n_starts, n_targets, n_anchors, n_terms, n_access, n_models,
//   n_region_boxes, has_corridor, cg_x0, cg_y0, cg_gx, cg_gy, cg_nx, cg_ny,
//   offgrid_pins (PIJL_OFFGRID_PIN_VIAS)
// dhdr (double): wrong_way, edge_price_pitches
// layer_i (int64, 6 per layer): horizontal, clear, via_cost, pitch_dbu, step, base
// layer_d (double, 1 per layer): half
// item_off (int64, nl + 1); item_raw (double, 4 n); item_tr (int64, 4 n);
//   item_skip, item_priced (uint8, n); item_cost (double, n)
// model_hdr (int64, 5 per model): n_pads, has_cut, cut_y0, cut_y1, tall_master
// pad_layer (int64), pad_off (int64, 4 per pad), pad_tall (uint8) for all pads in order
// pair_default (int64, nl), pair_masters_off (int64, nl + 1), pair_masters (int64),
//   pair_variant_extra (double, nl)
void* pijl_maze_search(const int64_t* hdr, const double* dhdr, const int64_t* xs, const int64_t* ys,
                       const int64_t* layer_i, const double* layer_d, const int64_t* points,
                       const int64_t* item_off, const double* item_raw, const int64_t* item_tr,
                       const uint8_t* item_skip, const uint8_t* item_priced, const double* item_cost,
                       const int64_t* access_layer, const double* access_rect,
                       const int64_t* model_hdr, const int64_t* pad_layer, const int64_t* pad_off,
                       const uint8_t* pad_tall, const int64_t* pair_default,
                       const int64_t* pair_masters_off, const int64_t* pair_masters,
                       const double* pair_variant_extra, const int64_t* region_boxes,
                       const uint8_t* cg_cells) {
    Search* s = new Search();
    int k = 0;
    s->nl = (int)hdr[k++];
    s->nx = hdr[k++];
    s->ny = hdr[k++];
    s->lo_x = hdr[k++]; s->lo_y = hdr[k++]; s->hi_x = hdr[k++]; s->hi_y = hdr[k++];
    s->edge_mode = (int)hdr[k++];
    s->max_exp = hdr[k++];
    i64 n_starts = hdr[k++], n_targets = hdr[k++], n_anchors = hdr[k++], n_terms = hdr[k++];
    s->n_access = (int)hdr[k++];
    i64 n_models = hdr[k++];
    i64 n_region_boxes = hdr[k++];
    s->has_corridor = hdr[k++] != 0;
    s->cg_x0 = hdr[k++]; s->cg_y0 = hdr[k++]; s->cg_gx = hdr[k++]; s->cg_gy = hdr[k++];
    s->cg_nx = hdr[k++]; s->cg_ny = hdr[k++];
    s->offgrid_pins = hdr[k++] != 0;
    s->wrong_way = dhdr[0];
    s->edge_price_pitches = dhdr[1];
    s->xs = xs;
    s->ys = ys;
    s->xi.reserve(s->nx);
    s->yi.reserve(s->ny);
    for (i64 i = 0; i < s->nx; ++i) s->xi.insert(xs[i], i);
    for (i64 i = 0; i < s->ny; ++i) s->yi.insert(ys[i], i);
    for (int l = 0; l < s->nl; ++l) {
        const int64_t* li = layer_i + 6 * l;
        s->horizontal.push_back((uint8_t)li[0]);
        s->clear.push_back(li[1]);
        s->via_cost.push_back(li[2]);
        s->pitch_dbu.push_back(li[3]);
        s->step.push_back(li[4]);
        s->base.push_back(li[5]);
        s->half.push_back(layer_d[l]);
    }
    const int64_t* p = points;
    s->starts.assign(p, p + 3 * n_starts); p += 3 * n_starts;
    s->targets.assign(p, p + 3 * n_targets); p += 3 * n_targets;
    s->anchors.assign(p, p + 3 * n_anchors); p += 3 * n_anchors;
    s->terms.assign(p, p + 3 * n_terms);
    s->layer_items.resize(s->nl);
    for (int l = 0; l < s->nl; ++l) {
        LayerItems& li = s->layer_items[l];
        i64 a = item_off[l], b = item_off[l + 1];
        li.n = (int)(b - a);
        li.raw = item_raw + 4 * a;
        li.tr = item_tr + 4 * a;
        li.skip = item_skip + a;
        li.priced = item_priced + a;
        li.cost = item_cost + a;
        li.build();
    }
    s->access_layer = access_layer;
    s->access_rect = access_rect;
    i64 pad = 0;
    for (i64 m = 0; m < n_models; ++m) {
        const int64_t* mh = model_hdr + 5 * m;
        Model mo;
        for (i64 j = 0; j < mh[0]; ++j, ++pad) {
            mo.pad_layer.push_back((int)pad_layer[pad]);
            for (int c = 0; c < 4; ++c) mo.pad_off.push_back(pad_off[4 * pad + c]);
            mo.pad_tall.push_back(pad_tall[pad]);
        }
        mo.has_cut = mh[1] != 0;
        mo.cut_y0 = mh[2];
        mo.cut_y1 = mh[3];
        mo.tall_master = mh[4] != 0;
        s->models.push_back(std::move(mo));
    }
    for (int l = 0; l < s->nl; ++l) {
        s->pair_default.push_back((int)pair_default[l]);
        std::vector<int> masters;
        for (i64 j = pair_masters_off[l]; j < pair_masters_off[l + 1]; ++j) masters.push_back((int)pair_masters[j]);
        s->pair_masters.push_back(masters);
        s->pair_variant_extra.push_back(pair_variant_extra[l]);
    }
    s->region_boxes.assign(region_boxes, region_boxes + 4 * n_region_boxes);
    s->cg_cells = cg_cells;
    s->has_region = n_region_boxes > 0 || s->has_corridor;
    s->run();
    return s;
}

int64_t pijl_maze_status(void* h) { return ((Search*)h)->status; }

// Settled vertices and the popped target's cost (for grid.SEARCH_STATS).
int64_t pijl_maze_info(void* h, double* goal_cost) {
    *goal_cost = ((Search*)h)->goal_cost;
    return ((Search*)h)->expansions_done;
}

int64_t pijl_maze_chain_len(void* h) { return (int64_t)((Search*)h)->chain.size(); }

// chain (goal first) as (layer, x, y) triples, and for each chain vertex its
// path_vias snapshot: counts[i], then pads as (layer, x0, y0, x1, y1).
int64_t pijl_maze_pad_total(void* h) {
    Search* s = (Search*)h;
    int64_t total = 0;
    for (i64 k : s->chain)
        for (int n = s->states[*s->state_of.find(k)].pv; n >= 0; n = s->nodes[n].next) total++;
    return total;
}

void pijl_maze_fill(void* h, int64_t* chain, int64_t* counts, int64_t* pads) {
    Search* s = (Search*)h;
    i64 off = 0;
    for (size_t i = 0; i < s->chain.size(); ++i) {
        i64 k = s->chain[i], l, x, y;
        s->unkey(k, l, x, y);
        chain[3 * i] = l; chain[3 * i + 1] = x; chain[3 * i + 2] = y;
        std::vector<int> list;
        for (int n = s->states[*s->state_of.find(k)].pv; n >= 0; n = s->nodes[n].next) list.push_back(n);
        counts[i] = (int64_t)list.size();
        // oldest first, as the Python tuple concatenation
        for (auto it = list.rbegin(); it != list.rend(); ++it) {
            const PadNode& pn = s->nodes[*it];
            pads[5 * off] = pn.layer;
            pads[5 * off + 1] = (int64_t)pn.box.x0;
            pads[5 * off + 2] = (int64_t)pn.box.y0;
            pads[5 * off + 3] = (int64_t)pn.box.x1;
            pads[5 * off + 4] = (int64_t)pn.box.y1;
            off++;
        }
    }
}

void pijl_maze_free(void* h) { delete (Search*)h; }

// The bend repair and via master choice after the search ask the same
// predicates again (grid._route_access_search's _finish).  These answer them
// from the finished search's state.  Each returns -2 when a vertex is off the
// track grid (the caller then uses the Python predicate).
static bool vertex_key(Search* s, const int64_t* v, int64_t& k) {
    if (v[0] < 0 || v[0] >= s->nl) return false;
    const int64_t* ix = s->xi.find(v[1]);
    const int64_t* iy = s->yi.find(v[2]);
    if (!ix || !iy) return false;
    k = s->key(v[0], *ix, *iy);
    return true;
}

static int push_pads(Search* s, const int64_t* pads, int64_t n) {
    int head = -1;
    for (int64_t i = 0; i < n; ++i) {
        const int64_t* p = pads + 5 * i;
        s->nodes.push_back(PadNode{(int)p[0], Box{(double)p[1], (double)p[2], (double)p[3], (double)p[4]},
                                   0, 0, head});
        head = (int)s->nodes.size() - 1;
    }
    return head;
}

int64_t pijl_maze_edge(void* h, const int64_t* a, const int64_t* b, double* penalty) {
    Search* s = (Search*)h;
    int64_t ak, bk;
    if (a[0] != b[0] || !vertex_key(s, a, ak) || !vertex_key(s, b, bk)) return -2;
    return s->edge_clear(ak, a[0], a[1], a[2], bk, b[1], b[2], *penalty) ? 1 : 0;
}

int64_t pijl_maze_via_model(void* h, int64_t model, const int64_t* a, const int64_t* b,
                            const int64_t* pads, int64_t npads, double* penalty) {
    Search* s = (Search*)h;
    int64_t ak, bk;
    if (!vertex_key(s, a, ak) || !vertex_key(s, b, bk) || a[0] == b[0]) return -2;
    size_t mark = s->nodes.size();
    int head = push_pads(s, pads, npads);
    bool ok = s->via_model_clear((int)model, ak, a[0], a[1], a[2], bk, b[0], head, *penalty);
    s->nodes.resize(mark);
    return ok ? 1 : 0;
}

int64_t pijl_maze_via_choice(void* h, const int64_t* a, const int64_t* b, const int64_t* pads,
                             int64_t npads, double* penalty) {
    Search* s = (Search*)h;
    int64_t ak, bk;
    if (!vertex_key(s, a, ak) || !vertex_key(s, b, bk) || a[1] != b[1] || a[2] != b[2] ||
        (a[0] - b[0] != 1 && b[0] - a[0] != 1))
        return -2;
    size_t mark = s->nodes.size();
    int head = push_pads(s, pads, npads);
    Box none{0, 0, 0, 0};
    int m = s->via_choice(ak, a[0], a[1], a[2], bk, b[0], head, false, none, *penalty);
    s->nodes.resize(mark);
    return m;
}

}  // extern "C"
