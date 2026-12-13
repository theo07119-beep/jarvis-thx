// Visual "estrelas" — Chuva de Estrelas: estrelas cadentes caem na diagonal
// sobre um campo de estrelas que cintilam. Falando/ouvindo, caem mais e mais
// brilhantes com o nivel da voz; pensando, aceleram. Canvas 2D leve:
// 70 estrelas fixas + ate 26 cadentes. Cores do tema (q.cores).
(function () {
  "use strict";
  var FIXAS = 70;
  var CADENTES = 26;
  var reduzido = typeof matchMedia === "function"
    && matchMedia("(prefers-reduced-motion: reduce)").matches;

  function hexRgb(hex, padrao) {
    var m = /^#?([0-9a-f]{6})$/i.exec(String(hex || ""));
    if (!m) return padrao;
    var n = parseInt(m[1], 16);
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  }
  function rgba(rgb, alfa) {
    return "rgba(" + rgb[0] + "," + rgb[1] + "," + rgb[2] + "," + alfa.toFixed(3) + ")";
  }

  JarvisVisuais.registrar({
    id: "estrelas",
    nome: "Chuva de Estrelas",
    descricao: "Estrelas cadentes caindo no ritmo da conversa.",
    paleta: "aura",
    hud: false,
    criar: function () {
      var fixas = [];
      for (var i = 0; i < FIXAS; i++) {
        fixas.push({
          x: Math.random(), y: Math.random(),
          fase: Math.random() * Math.PI * 2,
          tam: 0.6 + Math.random() * 1.5,
        });
      }
      var cadentes = [];
      function novaCadente() {
        return {
          x: Math.random() * 1.2 - 0.1, // fracao da largura (comeca fora, a esquerda)
          y: Math.random() * 0.45 - 0.15,
          velocidade: 0.22 + Math.random() * 0.30, // fracao da diagonal por segundo
          vida: 0,
          duracao: 1.1 + Math.random() * 0.9,
        };
      }
      for (var c = 0; c < CADENTES; c++) {
        var inicial = novaCadente();
        inicial.vida = Math.random() * inicial.duracao;
        cadentes.push(inicial);
      }
      var tLocal = 0;
      return {
        desenhar: function (ctx, q) {
          var passo = q.dt * (reduzido ? 0.15 : 1);
          tLocal += passo;
          var offline = q.estado === "offline";
          var cor = hexRgb(offline ? q.cores.erro
            : q.estado === "speaking" ? (q.cores.falando || q.cores.destaque)
            : (q.cores.ouvindo || q.cores.primaria), [125, 184, 255]);
          var clara = hexRgb(q.cores.clara, [214, 236, 255]);
          var escala = q.previa ? 0.7 : 1;

          // Campo de estrelas cintilando.
          for (var i = 0; i < FIXAS; i++) {
            var f = fixas[i];
            var cintila = 0.35 + 0.65 * Math.abs(Math.sin(tLocal * 1.6 + f.fase));
            ctx.fillStyle = rgba(clara, cintila * (0.35 + q.nivel * 0.4));
            ctx.beginPath();
            ctx.arc(q.x + f.x * q.w, q.y + f.y * q.h, f.tam * escala, 0, Math.PI * 2);
            ctx.fill();
          }

          // Cadentes: quantas estao "acesas" depende do estado e do nivel.
          var acesas = Math.round(CADENTES
            * Math.min(1, 0.25 + q.agitacao * 0.45 + q.nivel * 0.7));
          var diagonal = Math.hypot(q.w, q.h);
          var dirX = 0.82, dirY = 0.57; // cai para a direita e para baixo
          for (var k = 0; k < CADENTES; k++) {
            var e = cadentes[k];
            e.vida += passo * (0.7 + q.agitacao * 0.9);
            if (e.vida >= e.duracao) cadentes[k] = e = novaCadente();
            if (k >= acesas) continue;
            var u = e.vida / e.duracao; // 0..1
            var brilho = Math.sin(u * Math.PI); // nasce, brilha, some
            var avanco = e.velocidade * e.vida * diagonal;
            var hx = q.x + e.x * q.w + dirX * avanco;
            var hy = q.y + e.y * q.h + dirY * avanco;
            var cauda = diagonal * (0.05 + q.nivel * 0.07) * brilho;
            var grad = ctx.createLinearGradient(
              hx - dirX * cauda, hy - dirY * cauda, hx, hy);
            grad.addColorStop(0, rgba(cor, 0));
            grad.addColorStop(1, rgba(cor, brilho * (0.45 + q.nivel * 0.5)));
            ctx.strokeStyle = grad;
            ctx.lineWidth = (1.4 + q.nivel * 2) * escala;
            ctx.lineCap = "round";
            ctx.beginPath();
            ctx.moveTo(hx - dirX * cauda, hy - dirY * cauda);
            ctx.lineTo(hx, hy);
            ctx.stroke();
            ctx.fillStyle = rgba(clara, brilho * 0.95);
            ctx.beginPath();
            ctx.arc(hx, hy, (1.6 + q.nivel * 2) * escala, 0, Math.PI * 2);
            ctx.fill();
          }
        },
      };
    },
  });
})();
