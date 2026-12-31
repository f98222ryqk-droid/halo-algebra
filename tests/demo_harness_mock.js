#!/usr/bin/env node
// Mock-GPU test for the timing harness in demo/index.html.
// Runs the page's inline script in a Node vm with a fake DOM and a fake
// WebGPU device. The fake device runs the page's own JS kernel for the first
// 64 lanes, so the page's work check (verifyOutputs) passes on a good device
// and fails or stops when a dispatch is rejected.
//
// Run: node tests/demo_harness_mock.js
'use strict';
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const assert = require('assert');

const ROOT = path.dirname(path.dirname(path.resolve(__filename)));
const html = fs.readFileSync(path.join(ROOT, 'demo', 'index.html'), 'utf8');
const scripts = [...html.matchAll(/<script(?![^>]*type="wgsl")[^>]*>([\s\S]*?)<\/script>/g)].map(m => m[1]);
const code = scripts[scripts.length - 1];

const els = {};
function el(id) {
  if (!els[id]) {
    els[id] = {
      id, textContent: '', innerHTML: '', disabled: false, dataset: {},
      value: id === 'clock' ? '1000' : id === 'lanes' ? '4194304' : '',
      addEventListener() {}, focus() {}, insertAdjacentHTML() {},
    };
  }
  return els[id];
}
function resetEls() {
  for (const k of Object.keys(els)) { els[k].textContent = ''; els[k].innerHTML = ''; els[k].disabled = false; }
  els.lanes.value = '4194304';
  els.clock.value = '1000';
}

const ctx = {
  console, Math, Number, Object, Array, String, Boolean, BigInt, DataView, ArrayBuffer,
  Uint32Array, Float32Array, Promise, Error, Infinity, NaN, isFinite, parseFloat, parseInt,
  document: { getElementById: el },
  performance: { now: () => ctx.__now },
  window: { addEventListener() {} },
  navigator: {},
  GPUShaderStage: { COMPUTE: 4 },
  GPUBufferUsage: { STORAGE: 1, COPY_DST: 2, COPY_SRC: 4, MAP_READ: 8 },
  GPUMapMode: { READ: 1 },
  __now: 0,
};
vm.createContext(ctx);
vm.runInContext(code, ctx);

const page = vm.runInContext(
  '({ KERNEL_OP, refF64, toDouble, packFromFloat32Bits })', ctx);

// Fake WebGPU device.
// opts.reject: string message returned by popErrorScope for any dispatch.
// opts.msPerDispatch: fake clock advance per dispatch (coarse integer ms).
function makeDevice(opts = {}) {
  const buffers = new Map();
  const scopes = [];
  const state = { maxWorkgroups: 0, dispatches: 0, uncaptured: null, ms: opts.msPerDispatch || 20 };

  function execute(p, bg, count) {
    const e = bg.byBinding;
    const key = p.key;
    const kind = key[0];
    const op = key.slice(2);
    const params = new Uint32Array(e[6].buffer.data, e[6].offset, 4);
    const iters = params[0];
    const lanes = Math.min(64, count * 128);
    const weave = new Uint32Array(e[4].buffer.data);
    const fo = new Float32Array(e[5].buffer.data);
    for (let i = 0; i < lanes; i++) {
      if (kind === 'p') {
        const ain = new Uint32Array(e[0].buffer.data, e[0].offset + i * 16, 4);
        const bin = new Uint32Array(e[1].buffer.data, e[1].offset + i * 16, 4);
        let v = [ain[0], ain[1], ain[2], ain[3]];
        const b = [bin[0], bin[1], bin[2], bin[3]];
        for (let k = 0; k < iters; k++) v = page.KERNEL_OP[op](v, b);
        const out = e[4].offset / 4 + i * 4;
        weave[out] = v[0]; weave[out + 1] = v[1]; weave[out + 2] = v[2]; weave[out + 3] = v[3];
      } else {
        const fa = new Float32Array(e[2].buffer.data, e[2].offset);
        const fb = new Float32Array(e[3].buffer.data, e[3].offset);
        let v = Math.fround(fa[i]);
        const b = Math.fround(fb[i]);
        for (let k = 0; k < iters; k++) v = Math.fround(page.refF64(op, v, b));
        fo[e[5].offset / 4 + i] = v;
      }
    }
  }

  function submitOps(ops) {
    for (const o of ops) {
      if (o.t === 'dispatch') {
        state.dispatches++;
        ctx.__now += state.ms;
        if (opts.reject) {
          const err = { message: opts.reject };
          if (scopes.length) scopes[scopes.length - 1] = err;
          else state.uncaptured = err.message;
          continue;
        }
        state.maxWorkgroups = Math.max(state.maxWorkgroups, o.n);
        execute(o.pipeline, o.bg, o.n);
      } else if (o.t === 'copy') {
        const dst = new Uint8Array(o.dst.data, o.dstOff, o.size);
        dst.set(new Uint8Array(o.src.data, o.srcOff, o.size));
      }
    }
  }

  const dev = {
    createBuffer(desc) {
      const b = {
        data: new ArrayBuffer(desc.size), size: desc.size,
        async mapAsync() {}, getMappedRange() { return b.data; }, unmap() {}, destroy() {},
      };
      buffers.set(b, b);
      return b;
    },
    createBindGroup(desc) {
      const byBinding = {};
      for (const en of desc.entries) byBinding[en.binding] = en.resource;
      return { byBinding };
    },
    createCommandEncoder() {
      const ops = [];
      let curPipe = null, curBg = null;
      return {
        beginComputePass() {
          return {
            setPipeline(p) { curPipe = p; },
            setBindGroup(i, bg) { curBg = bg; },
            dispatchWorkgroups(n) { ops.push({ t: 'dispatch', pipeline: curPipe, bg: curBg, n }); },
            end() {},
          };
        },
        copyBufferToBuffer(src, srcOff, dst, dstOff, size) { ops.push({ t: 'copy', src, srcOff, dst, dstOff, size }); },
        finish() { return ops; },
      };
    },
    pushErrorScope() { scopes.push(null); },
    async popErrorScope() { return scopes.pop(); },
    queue: {
      writeBuffer(buf, offset, src) {
        const bytes = src instanceof ArrayBuffer
          ? new Uint8Array(src)
          : new Uint8Array(src.buffer, src.byteOffset, src.byteLength);
        new Uint8Array(buf.data, offset, bytes.length).set(bytes);
      },
      submit(list) { for (const ops of list) submitOps(ops); },
      async onSubmittedWorkDone() {},
    },
  };
  return { dev, state };
}

function setupG(dev, limits) {
  const pipes = {};
  for (const op of ['add', 'sub', 'mul', 'div']) {
    pipes['p_' + op] = { key: 'p_' + op };
    pipes['f_' + op] = { key: 'f_' + op };
  }
  ctx.__G = { device: dev, pipelines: pipes, limits, align: 256, bgl: {} };
  vm.runInContext('G = globalThis.__G; lastPerf = null;', ctx);
}

(async () => {
  // 1. Workgroup size in the WGSL and in the page constant.
  assert.strictEqual((html.match(/@compute @workgroup_size\(128\)/g) || []).length, 8, '8 entry points with workgroup size 128');
  assert.ok(!/@compute @workgroup_size\(64\)/.test(html), 'no stale workgroup size 64');
  assert.strictEqual(vm.runInContext('WORKGROUP_SIZE', ctx), 128);

  // 2. Apple GPU limit: maxComputeWorkgroupsPerDimension = 65535.
  //    4,194,304 lanes at 128 lanes per group = 32,768 groups, within 65,535.
  {
    const { dev, state } = makeDevice();
    setupG(dev, { maxComputeWorkgroupsPerDimension: 65535 });
    const fit = vm.runInContext('fitLanesToLimits(4194304)', ctx);
    assert.strictEqual(fit.lanes, 4194304, 'lanes kept');
    assert.strictEqual(fit.workgroups, 32768, 'workgroups = lanes / 128');
    assert.ok(fit.workgroups <= 65535, 'workgroups within limit');
    assert.strictEqual(fit.adjusted, false, 'no adjustment needed');

    resetEls();
    await vm.runInContext('runBenchmark()', ctx);
    const out = el('perf-out').innerHTML;
    assert.ok(/work verified: 64\/64 lanes match/.test(out), 'work verified on the Apple limit');
    assert.ok(/<table>/.test(out), 'timing table shown');
    assert.ok(state.maxWorkgroups === 32768, 'all dispatches used 32,768 workgroups, got ' + state.maxWorkgroups);
    assert.ok(!/WORK NOT EXECUTED/.test(out), 'no WORK NOT EXECUTED');
    const itersMax = vm.runInContext('Math.max(...OPS.map(op => lastPerf.results[op].iters))', ctx);
    assert.ok(itersMax <= 200, 'iters capped at 200, got ' + itersMax);
    console.log('PASS workgroups: Apple limit 65535 -> 4,194,304 lanes = 32,768 workgroups, verified 64/64');
  }

  // 3. A lower limit: the page uses fewer lanes and says so on the page.
  {
    const { dev, state } = makeDevice();
    setupG(dev, { maxComputeWorkgroupsPerDimension: 1024 });
    resetEls();
    await vm.runInContext('runBenchmark()', ctx);
    const out = el('perf-out').innerHTML;
    assert.ok(/maxComputeWorkgroupsPerDimension = 1,024/.test(out), 'lane note printed on the page');
    assert.ok(/uses 131,072 lanes \(1,024 workgroups\)/.test(out), 'chosen lane count printed');
    assert.ok(/131,072/.test(el('status').textContent), 'lane note printed in the status line');
    assert.ok(state.maxWorkgroups === 1024, 'dispatches fit the 1,024 limit, got ' + state.maxWorkgroups);
    assert.ok(/<table>/.test(out), 'timing table shown at the reduced lane count');
    console.log('PASS limit clamp: 4,194,304 lanes under limit 1024 -> 131,072 lanes (1,024 workgroups), note printed');
  }

  // 4. A rejected dispatch: exact validation message, no timing numbers.
  {
    const msg = 'GPUValidationError: dispatchWorkgroups(32768) exceeds maxComputeWorkgroupsPerDimension (1024)';
    const { dev } = makeDevice({ reject: msg });
    setupG(dev, { maxComputeWorkgroupsPerDimension: 65535 });
    resetEls();
    await vm.runInContext('runBenchmark()', ctx);
    const out = el('perf-out').innerHTML;
    const status = el('status').textContent;
    assert.ok(out.includes(msg), 'validation message text on the page');
    assert.ok(status.includes(msg), 'validation message text in the status line');
    assert.ok(!/<table>/.test(out), 'no timing table after a validation error');
    assert.ok(!/lanes \/ s/.test(out), 'no timing numbers after a validation error');
    assert.strictEqual(vm.runInContext('lastPerf', ctx), null, 'lastPerf cleared');
    console.log('PASS rejected dispatch: message shown, no timing table, status line: ' + status);
  }

  // 5. Finite chains at the 200-iter cap for all ops and both paths.
  {
    const { dev } = makeDevice();
    setupG(dev, { maxComputeWorkgroupsPerDimension: 65535 });
    ctx.__buf = vm.runInContext('makeBuffers(256, perfInputFiller)', ctx);
    ctx.__args = ['add', ctx.__buf];
    for (const op of ['add', 'sub', 'mul', 'div']) {
      vm.runInContext(`setIters(__buf, 200)`, ctx);
      await vm.runInContext(`dispatchOnce(G.pipelines['p_${op}'], __buf.bindGroup, 2)`, ctx);
      await vm.runInContext(`dispatchOnce(G.pipelines['f_${op}'], __buf.bindGroup, 2)`, ctx);
      ctx.__args = [op, ctx.__buf, 256, 200];
      const v = await vm.runInContext('verifyOutputs(__args[0], __args[1], __args[2], __args[3])', ctx);
      assert.ok(v.packedAll, `${op} packed 200-iter chain matches (${v.packedOk}/${v.n})`);
      assert.ok(v.f32All, `${op} f32 200-iter chain matches (${v.f32Ok}/${v.n})`);
      // Outputs must be finite, not overflowed.
      const pBytes = await vm.runInContext('readBack(__buf.outputBuf, 0, 64 * 16)', ctx);
      const fBytes = await vm.runInContext('readBack(__buf.outputBuf, __buf.offFO * 4, 64 * 4)', ctx);
      const u = new Uint32Array(pBytes);
      const f = new Float32Array(fBytes);
      for (let i = 0; i < 64; i++) {
        const d = page.toDouble([u[4 * i], u[4 * i + 1], u[4 * i + 2], u[4 * i + 3]]);
        assert.ok(Number.isFinite(d), `${op} packed lane ${i} finite: ${d}`);
        assert.ok(Number.isFinite(f[i]), `${op} f32 lane ${i} finite: ${f[i]}`);
      }
    }
    // approxEqual: same-sign infinities match, opposite signs and NaN do not.
    assert.strictEqual(vm.runInContext('approxEqual(Infinity, Infinity, 1e-12)', ctx), true);
    assert.strictEqual(vm.runInContext('approxEqual(-Infinity, -Infinity, 1e-12)', ctx), true);
    assert.strictEqual(vm.runInContext('approxEqual(Infinity, -Infinity, 1e-12)', ctx), false);
    assert.strictEqual(vm.runInContext('approxEqual(NaN, NaN, 1e-12)', ctx), false);
    console.log('PASS finite chains: 200 iters, add/sub/mul/div finite and 64/64 match on both paths');
  }

  console.log('RESULT: PASS (mock GPU)');
})().catch(e => { console.error('FAIL', e && e.stack ? e.stack : e); process.exit(1); });
