/* Анимированный фон «стеклянные складки» (WebGL-шейдер из GradFlow, перенос React-компонента на чистый JS).
   Использование: AsvtGlassFold.mount(элемент, {color1, color2, color3, speed, scale, noise}) → {update(opts), destroy()}
   Рисует canvas на весь элемент. Без WebGL ничего не делает (остаётся обычный фон элемента). */
(function () {
  "use strict";
  var VERTEX = "attribute vec2 position; varying vec2 vUv; void main(){ vUv = position*0.5+0.5; gl_Position = vec4(position,0.0,1.0); }";
  var FRAGMENT = [
    "precision highp float;",
    "uniform float u_time; uniform vec3 u_color1; uniform vec3 u_color2; uniform vec3 u_color3;",
    "uniform float u_scale; uniform float u_noise; uniform vec2 u_resolution; varying vec2 vUv;",
    "float grain(vec2 st){ return fract(sin(dot(st, vec2(12.9898,78.233))) * 43758.5453); }",
    "vec2 centered(vec2 uv){ vec2 p = uv - 0.5; p.x *= u_resolution.x / max(u_resolution.y,1.0); return p; }",
    "mat2 rot(float a){ float s = sin(a); float c = cos(a); return mat2(c,-s,s,c); }",
    "vec3 shade(vec2 uv, float time){",
    "  vec2 q = rot(0.6) * centered(uv) * 2.0 * u_scale;",
    "  float t = time * 0.6;",
    "  float pixel = 2.0 * u_scale / max(u_resolution.y,1.0);",
    "  vec3 color = mix(u_color2, u_color2 * 0.45, clamp(length(centered(uv)) * 1.3, 0.0, 1.0));",
    "  for (int i = 0; i < 6; i++) {",
    "    float fi = float(i);",
    "    float bend = mod(fi, 2.0) * 2.0 - 1.0;",
    "    float crease = (fi - 2.5) * 0.4 + 0.26 * sin(q.x * (1.05 + 0.12 * fi) + fi * 1.9 + t * (0.25 + 0.05 * fi)) + 0.1 * bend * q.x * q.x;",
    "    float s = q.y - crease;",
    "    float pane = smoothstep(-pixel, pixel, s);",
    "    float back = max(s, 0.0);",
    "    float body = exp(-back * 1.7);",
    "    float fresnel = exp(-back * 8.0);",
    "    float rim = exp(-back * 80.0);",
    "    float inner = exp(-pow((back - 0.045) / 0.014, 2.0));",
    "    float bloom = exp(-abs(s) * 20.0);",
    "    vec3 tint = mix(u_color1, u_color3, clamp(fresnel * 0.6 + 0.08 + 0.14 * sin(fi * 2.1 + q.x * 0.8 + t * 0.2), 0.0, 1.0));",
    "    vec3 light = tint * pane * (body * 0.42 + fresnel * 0.4) + u_color3 * (pane * (rim * 0.6 + inner * 0.12) + bloom * 0.1);",
    "    color += light * (1.0 - color);",
    "  }",
    "  return clamp(color, 0.0, 1.0);",
    "}",
    "void main(){",
    "  vec3 color = shade(vUv, u_time);",
    "  if (u_noise > 0.001) { float g = grain(vUv * 200.0 + u_time * 0.1); color *= 1.0 - u_noise * 0.4 + u_noise * g * 0.4; }",
    "  gl_FragColor = vec4(color, 1.0);",
    "}"
  ].join("\n");

  function hex(h) {
    h = String(h).replace("#", "");
    if (h.length === 3) h = h.split("").map(function (c) { return c + c; }).join("");
    var n = parseInt(h, 16);
    return [((n >> 16) & 255) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255];
  }
  function compile(gl, type, src) {
    var s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s); return s;
  }

  function mount(host, opts) {
    var p = Object.assign({ color1: "#1e3cc8", color2: "#06081e", color3: "#96d7ff", speed: 0.5, scale: 1, noise: 0.12, resolution: 1, fps: 30 }, opts || {});
    var canvas = document.createElement("canvas");
    canvas.setAttribute("aria-hidden", "true");
    canvas.style.cssText = "position:absolute;inset:0;display:block;width:100%;height:100%";
    var gl = canvas.getContext("webgl", { antialias: false, alpha: false });
    if (!gl) return { update: function () {}, destroy: function () {} };
    host.insertBefore(canvas, host.firstChild);

    var prog = gl.createProgram();
    gl.attachShader(prog, compile(gl, gl.VERTEX_SHADER, VERTEX));
    gl.attachShader(prog, compile(gl, gl.FRAGMENT_SHADER, FRAGMENT));
    gl.linkProgram(prog); gl.useProgram(prog);
    var buf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, -1, 1, 1, -1, 1, 1]), gl.STATIC_DRAW);
    var pos = gl.getAttribLocation(prog, "position");
    gl.enableVertexAttribArray(pos); gl.vertexAttribPointer(pos, 2, gl.FLOAT, false, 0, 0);
    var U = {}; ["u_time", "u_color1", "u_color2", "u_color3", "u_scale", "u_noise", "u_resolution"].forEach(function (n) { U[n] = gl.getUniformLocation(prog, n); });

    var elapsed = 0, last = null, frame = 0, dead = false;
    function resize() {
      var dpr = p.resolution * Math.min(window.devicePixelRatio || 1, 1.5);   /* доля от размера экрана: плавный фон не требует полного разрешения, так намного легче */
      var w = Math.max(1, Math.round(canvas.clientWidth * dpr)), h = Math.max(1, Math.round(canvas.clientHeight * dpr));
      if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
      gl.viewport(0, 0, w, h);
    }
    function draw(now) {
      if (last !== null) elapsed += Math.min((now - last) / 1000, 0.1) * p.speed;
      last = now; resize();
      gl.uniform1f(U.u_time, elapsed);
      gl.uniform3fv(U.u_color1, hex(p.color1)); gl.uniform3fv(U.u_color2, hex(p.color2)); gl.uniform3fv(U.u_color3, hex(p.color3));
      gl.uniform1f(U.u_scale, p.scale); gl.uniform1f(U.u_noise, p.noise);
      gl.uniform2f(U.u_resolution, canvas.width, canvas.height);
      gl.drawArrays(gl.TRIANGLES, 0, 6);
    }
    var still = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    var lastDraw = 0, slow = 0, minRes = 0.5;
    function adapt(gap) { slow = gap > 50 ? slow + 1 : Math.max(0, slow - 1); if (slow > 20 && p.resolution > minRes) { p.resolution = Math.max(minRes, p.resolution - 0.15); slow = 0; } }   /* если кадры идут реже ~20 в секунду — слабый ноутбук сам получит меньше пикселей */
    function loop(now) { if (dead) return; if (!still) frame = requestAnimationFrame(loop); if (now - lastDraw < 1000 / p.fps - 2) return; var gap = lastDraw ? now - lastDraw : 0; lastDraw = now; if (!document.hidden) { draw(now); if (gap) adapt(gap); } }
    frame = requestAnimationFrame(loop);
    var onResize = function () { if (still) draw(performance.now()); };
    window.addEventListener("resize", onResize);

    return {
      update: function (o) { Object.assign(p, o || {}); },
      destroy: function () { dead = true; cancelAnimationFrame(frame); window.removeEventListener("resize", onResize); gl.deleteBuffer(buf); gl.deleteProgram(prog); canvas.remove(); }
    };
  }
  window.AsvtGlassFold = { mount: mount };
})();
