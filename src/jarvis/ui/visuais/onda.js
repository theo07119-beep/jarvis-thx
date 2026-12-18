// Visual "onda" — Onda Sonora: barras verticais espelhadas que dancam com a voz.
// Ouvindo, as barras sobem com o nivel do microfone; falando, com a voz do
// Jarvis; pensando, uma onda viajante varre as barras. Canvas 2D leve:
// 56 barras, sem alocacao por quadro alem das strings de cor.
(function () {
  "use strict";
  var N = 56;
  var reduzido = typeof matchMedia === "function"
    && matchMedia("(prefers-reduced-motion: reduce)").matches;

  function hexRgb(hex, padrao) {
    var m = /^#?([0-9a-f]{6})$/i.exec(String(hex || ""));
    if (!m) return padrao;
    var n = parseInt(m[1], 16);
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  }

  JarvisVisuais.registrar({
    id: "onda",
    nome: "Onda Sonora",
    descricao: "Barras de som que dançam com a sua voz e com a do Vértice.",
    paleta: "aurora",
    hud: false,
    criar: function () {
      var alturas = new Float32Array(N);
      var fases = new Float32Array(N);
      for (var i = 0; i < N; i++) fases[i] = Math.random() * Math.PI * 2;
      var tLocal = 0;
      return {
        desenhar: function (ctx, q) {
          tLocal += q.dt * (reduzido ? 0.15 : 1);
          var t = tLocal;
          var cx = q.x + q.w / 2, cy = q.y + q.h / 2;
          var largura = Math.min(q.w * 0.86, 900);
          var maxAlt = Math.min(q.h * 0.34, 260);
          var passo = largura / N;
          var barra = Math.max(2, passo * 0.55);
          var cor = q.estado === "offline" ? q.cores.erro
            : q.estado === "speaking" ? (q.cores.falando || q.cores.destaque)
            : q.estado === "thinking" ? (q.cores.pensando || q.cores.escura)
            : (q.cores.ouvindo || q.cores.primaria);
          var rgb = hexRgb(cor, [56, 225, 255]);
          var energia = 0.12 + q.agitacao * 0.35 + q.nivel * 0.9;
          for (var i = 0; i < N; i++) {
            var u = i / (N - 1); // 0..1
            var envelope = Math.sin(u * Math.PI); // mais alto no meio
            var onda = 0.5 + 0.5 * Math.sin(t * (2.2 + q.agitacao * 3) + u * 9 - fases[i] * 0.3);
            var alvo = maxAlt * envelope * (0.08 + energia * (0.35 + 0.65 * onda));
            if (q.estado === "thinking") {
              alvo *= 0.55 + 0.45 * Math.sin(t * 4 - u * 12);
            }
            alturas[i] += (alvo - alturas[i]) * Math.min(1, q.dt * 14);
            var h = Math.max(3, alturas[i]);
            var x = cx - largura / 2 + i * passo + (passo - barra) / 2;
            var alfa = 0.35 + 0.65 * envelope;
            ctx.fillStyle = "rgba(" + rgb[0] + "," + rgb[1] + "," + rgb[2] + "," + alfa.toFixed(3) + ")";
            ctx.beginPath();
            if (ctx.roundRect) ctx.roundRect(x, cy - h, barra, h * 2, barra / 2);
            else ctx.rect(x, cy - h, barra, h * 2);
            ctx.fill();
          }
          // linha central fina, como o eixo do som
          ctx.strokeStyle = "rgba(" + rgb[0] + "," + rgb[1] + "," + rgb[2] + ",0.25)";
          ctx.lineWidth = 1;
          ctx.beginPath();
          ctx.moveTo(cx - largura / 2, cy);
          ctx.lineTo(cx + largura / 2, cy);
          ctx.stroke();
        },
      };
    },
  });
})();
