// Visual "nebula" — Nebulosa: nuvem de particulas coloridas respirando ao
// redor de um centro luminoso. Ouvindo/falando, a nuvem abre com o nivel da
// voz; pensando, gira mais rapido. Canvas 2D leve: ~110 particulas.
(function () {
  "use strict";
  var reduzido = typeof matchMedia === "function"
    && matchMedia("(prefers-reduced-motion: reduce)").matches;

  function hexRgb(hex, padrao) {
    var m = /^#?([0-9a-f]{6})$/i.exec(String(hex || ""));
    if (!m) return padrao;
    var n = parseInt(m[1], 16);
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  }

  JarvisVisuais.registrar({
    id: "nebula",
    nome: "Nebulosa",
    descricao: "Nuvem de partículas coloridas respirando com a sua voz.",
    paleta: "aurora",
    hud: false,
    criar: function () {
      var particulas = [];
      for (var i = 0; i < 110; i++) {
        particulas.push({
          ang: Math.random() * Math.PI * 2,
          raio: 0.15 + Math.pow(Math.random(), 0.7) * 0.95,
          vel: 0.05 + Math.random() * 0.22,
          tam: 0.8 + Math.random() * 2.6,
          fase: Math.random() * Math.PI * 2,
          tom: i % 3,
        });
      }
      var tLocal = 0;
      var giro = 0;
      return {
        desenhar: function (ctx, q) {
          var passoTempo = q.dt * (reduzido ? 0.12 : 1);
          tLocal += passoTempo;
          giro += passoTempo * (0.10 + q.agitacao * 0.45);
          var t = tLocal;
          var cx = q.x + q.w / 2, cy = q.y + q.h / 2;
          var base = Math.min(q.w, q.h) * 0.36;
          var cor = q.estado === "offline" ? q.cores.erro
            : q.estado === "speaking" ? (q.cores.falando || q.cores.destaque)
            : q.estado === "thinking" ? (q.cores.pensando || q.cores.primaria)
            : (q.cores.ouvindo || q.cores.primaria);
          var tons = [
            hexRgb(cor, [120, 160, 255]),
            hexRgb(q.cores.clara, [190, 220, 255]),
            hexRgb(q.cores.destaque, [255, 210, 240]),
          ];
          // respiracao da nuvem: abre e fecha devagar, mais com a voz
          var respiro = 1 + Math.sin(t * 0.9) * 0.07 + q.nivel * 0.28;
          // brilho central difuso
          var rgb = tons[0];
          var grad = ctx.createRadialGradient(cx, cy, 0, cx, cy, base * 1.25 * respiro);
          grad.addColorStop(0, "rgba(255,255,255," + (0.35 + q.nivel * 0.4).toFixed(3) + ")");
          grad.addColorStop(0.35, "rgba(" + rgb[0] + "," + rgb[1] + "," + rgb[2] + ",0.30)");
          grad.addColorStop(1, "rgba(" + rgb[0] + "," + rgb[1] + "," + rgb[2] + ",0)");
          ctx.fillStyle = grad;
          ctx.beginPath();
          ctx.arc(cx, cy, base * 1.25 * respiro, 0, Math.PI * 2);
          ctx.fill();
          // particulas em orbita lenta, elipse achatada como nuvem de gas
          for (var i = 0; i < particulas.length; i++) {
            var p = particulas[i];
            p.ang += passoTempo * p.vel * (0.6 + q.agitacao * 1.4);
            var r = base * p.raio * respiro
              * (1 + Math.sin(t * 1.3 + p.fase) * 0.06);
            var x = cx + Math.cos(p.ang + giro) * r;
            var y = cy + Math.sin(p.ang + giro) * r * 0.72;
            var cintila = 0.45 + 0.55 * (0.5 + 0.5 * Math.sin(t * 2.2 + p.fase));
            var c = tons[p.tom];
            ctx.fillStyle = "rgba(" + c[0] + "," + c[1] + "," + c[2] + ","
              + (cintila * (0.35 + q.nivel * 0.55)).toFixed(3) + ")";
            ctx.beginPath();
            ctx.arc(x, y, p.tam * (1 + q.nivel * 0.8), 0, Math.PI * 2);
            ctx.fill();
          }
        },
      };
    },
  });
})();
