"""Render the product photos: python -m demo_sites.render_products [passes] [1-7 ...]

Needs a GPU. The finished images are committed, so this only matters if you change a product.
"""
import base64
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).parent
NAMES = {1: "1", 2: "2", 3: "3", 4: "4", 5: "5", 6: "6", 7: "group"}
JS = """async ([src, scene, w, h, passes]) => {
 const c = document.createElement('canvas'); c.width = w; c.height = h; const g = c.getContext('webgl2', {preserveDrawingBuffer: true});
 g.getExtension('EXT_color_buffer_float');
 const vs = '#version 300 es\\nvoid main(){vec2 p=vec2(gl_VertexID==1?3.:-1.,gl_VertexID==2?3.:-1.);gl_Position=vec4(p,0,1);}';
 const make = fs => { const p = g.createProgram(); for (const [t, s] of [[g.VERTEX_SHADER, vs], [g.FRAGMENT_SHADER, fs]]) { const x = g.createShader(t); g.shaderSource(x, s); g.compileShader(x);
   if (!g.getShaderParameter(x, g.COMPILE_STATUS)) throw new Error(g.getShaderInfoLog(x)); g.attachShader(p, x); } g.linkProgram(p); return p; };
 const trace = make(src), show = make(`#version 300 es
 precision highp float; uniform sampler2D t; uniform float n; uniform int scene; out vec4 o; void main(){ vec3 c=texelFetch(t,ivec2(gl_FragCoord.xy),0).rgb/n*(scene==7?.50:.40); c=(c*(2.51*c+.03))/(c*(2.43*c+.59)+.14); o=vec4(pow(clamp(c,0.,1.),vec3(1./2.2)),1); }`);
 const tex = [0, 1].map(() => { const t = g.createTexture(), f = g.createFramebuffer(); g.bindTexture(g.TEXTURE_2D, t); g.texImage2D(g.TEXTURE_2D, 0, g.RGBA32F, w, h, 0, g.RGBA, g.FLOAT, null);
   g.texParameteri(g.TEXTURE_2D, g.TEXTURE_MIN_FILTER, g.NEAREST); g.texParameteri(g.TEXTURE_2D, g.TEXTURE_MAG_FILTER, g.NEAREST); g.bindFramebuffer(g.FRAMEBUFFER, f); g.framebufferTexture2D(g.FRAMEBUFFER, g.COLOR_ATTACHMENT0, g.TEXTURE_2D, t, 0); return {t, f}; });
 g.viewport(0, 0, w, h); g.useProgram(trace); const U = n => g.getUniformLocation(trace, n); g.uniform1i(U('S'), scene); g.uniform2f(U('R'), w, h);
 for (let i = 0; i < passes; i++) { g.bindTexture(g.TEXTURE_2D, tex[i % 2].t); g.bindFramebuffer(g.FRAMEBUFFER, tex[1 - i % 2].f); g.uniform1i(U('F'), i); g.drawArrays(g.TRIANGLES, 0, 3);
   if (i % 4 === 3) { g.readPixels(0, 0, 1, 1, g.RGBA, g.FLOAT, new Float32Array(4)); await new Promise(r => setTimeout(r)); } }
 g.useProgram(show); g.bindFramebuffer(g.FRAMEBUFFER, null); g.bindTexture(g.TEXTURE_2D, tex[passes % 2].t); g.uniform1f(g.getUniformLocation(show, 'n'), passes); g.uniform1i(g.getUniformLocation(show, 'scene'), scene); g.drawArrays(g.TRIANGLES, 0, 3);
 return [c.toDataURL('image/jpeg', .88), g.getParameter(g.RENDERER)]; }"""


def main():
    passes = int(sys.argv[1]) if len(sys.argv) > 1 else 220
    scenes = [int(a) for a in sys.argv[2:]] or list(NAMES)
    small = passes < 60
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chromium", args=["--use-angle=metal", "--ignore-gpu-blocklist"] if sys.platform == "darwin" else [])
        page = browser.new_page()
        page.set_default_timeout(0)
        for s in scenes:
            w, h = (1800, 760) if s == 7 else (1000, 800)
            if small:
                w, h = w // 2, h // 2
            data, gpu = page.evaluate(JS, [(HERE / "products.glsl").read_text(), s, w, h, passes])
            out = HERE / "static" / "products" / f"{NAMES[s]}.jpg"
            out.write_bytes(base64.b64decode(data.split(",")[1]))
            print(out.name, gpu, flush=True)
        browser.close()


if __name__ == "__main__":
    main()
