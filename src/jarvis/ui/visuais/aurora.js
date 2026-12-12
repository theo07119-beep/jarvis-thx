// Visual "aurora" — Aurora: cortinas de luz colorida fluindo como a aurora
// boreal, com estrelas ao fundo. As cores esquentam quando ele fala e a
// cortina ondula mais rapido quando ele pensa. Canvas 2D leve: 5 faixas
// com gradiente, sem alocacao pesada por quadro.
(function () {
  "use strict";
  var reduzido = typeof matchMedia === "function"
    && matchMedia("(prefers-reduced-motion: reduce)").matches;
  var FAIXAS = [
    { cor: [46, 230, 160], base: 0.30, amp: 0.10, vel: 0.35, fase: 0.0 },
    { cor: [56, 225, 255], base: 0.38, amp: 0.12, vel: 0.28, fase: 1.7 },
    { cor: [139, 124, 255], base: 0.46, amp: 0.11, vel: 0.22, fase: 3.4 },
    { cor: [255, 110, 199], base: 0.54, amp: 0.09, vel: 0.18, fase: 5.1 },
    { cor: [255, 178, 63], base: 0.62, amp: 0.07, vel: 0.14, fase: 2.6 },
  ];

  JarvisVisuais.registrar({
    id: "aurora",
    nome: "Aurora",
    descricao: "Cortinas de luz colorida fluindo, como a aurora boreal.",
    paleta: "aurora",
    hud: false,
    criar: function () {
      var estrelas = [];
      for (var i = 0; i < 130; i++) {
        estrelas.push({
          x: Math.random(), y: Math.random() * 0.85,
          r: 0.6 + Math.random() * 1.4, f: Math.random() * Math.PI * 2,
        });
      }
      var tLocal = 0;
      return {
        desenhar: function (ctx, q) {
          tLocal += q.dt * (reduzido ? 0.12 : 1) * (0.7 + q.agitacao * 0.9);
          var t = tLocal;
          // estrelas piscando devagar
          for (var i = 0; i < estrelas.length; i++) {
            var e = estrelas[i];
            var alfa = 0.25 + 0.55 * (0.5 + 0.5 * Math.sin(t * 1.4 + e.f));
            ctx.fillStyle = "rgba(230,241,255," + alfa.toFixed(3) + ")";
            ctx.beginPath();
            ctx.arc(q.x + e.x * q.w, q.y + e.y * q.h, e.r, 0, Math.PI * 2);
            ctx.fill();
          }
          var brilho = 0.5 + q.nivel * 0.8 + (q.estado === "speaking" ? 0.25 : 0);
          if (q.estado === "offline") brilho = 0.18;
          for (var f = 0; f < FAIXAS.length; f++) {
            var faixa = FAIXAS[f];
            var grad = ctx.createLinearGradient(0, q.y, 0, q.y + q.h);
            var a = Math.min(0.5, 0.30 * brilho);
            grad.addColorStop(0, "rgba(" + faixa.cor[0] + "," + faixa.cor[1] + "," + faixa.cor[2] + ",0)");
            grad.addColorStop(faixa.base, "rgba(" + faixa.cor[0] + "," + faixa.cor[1] + "," + faixa.cor[2] + "," + a.toFixed(3) + ")");
            grad.addColorStop(1, "rgba(" + faixa.cor[0] + "," + faixa.cor[1] + "," + faixa.cor[2] + ",0)");
            ctx.fillStyle = grad;
            ctx.beginPath();
            var passos = 48;
            for (var s = 0; s <= passos; s++) {
              var u = s / passos;
              var x = q.x + u * q.w;
              var y = q.y + q.h * (faixa.base
                + Math.sin(u * 5.2 + t * faixa.vel * 4 + faixa.fase) * faixa.amp
                + Math.sin(u * 11 + t * faixa.vel * 7 + faixa.fase * 2) * faixa.amp * 0.35
                - q.nivel * 0.05);
              if (s === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
            }
            ctx.lineTo(q.x + q.w, q.y + q.h);
            ctx.lineTo(q.x, q.y + q.h);
            ctx.closePath();
            ctx.fill();
          }
        },
      };
    },
  });
})();
