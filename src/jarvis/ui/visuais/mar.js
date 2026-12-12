// Visual "mar" — Mar de Luz: ondas senoidais luminosas em camadas, como um
// mar calmo a noite. Ouvindo/falando, as ondas sobem com o nivel da voz;
// pensando, viajam mais rapido. Canvas 2D leve: 5 ondas preenchidas.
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
    id: "mar",
    nome: "Mar de Luz",
    descricao: "Ondas luminosas que sobem e descem com a sua voz.",
    paleta: "petroleo",
    hud: false,
    criar: function () {
      var CAMADAS = 5;
      var tLocal = 0;
      return {
        desenhar: function (ctx, q) {
          tLocal += q.dt * (reduzido ? 0.15 : 1);
          var t = tLocal;
          var largura = Math.min(q.w * 0.92, 980);
          var x0 = q.x + (q.w - largura) / 2;
          var cy = q.y + q.h / 2;
          var cor = q.estado === "offline" ? q.cores.erro
            : q.estado === "speaking" ? (q.cores.falando || q.cores.destaque)
            : q.estado === "thinking" ? (q.cores.pensando || q.cores.primaria)
            : (q.cores.ouvindo || q.cores.primaria);
          var rgb = hexRgb(cor, [60, 200, 220]);
          var clara = hexRgb(q.cores.clara, [200, 245, 255]);
          var velocidade = 0.7 + q.agitacao * 1.8;
          var energia = 0.35 + q.agitacao * 0.5 + q.nivel * 1.6;
          var fundo = cy + Math.min(q.h * 0.36, 280);
          for (var camada = 0; camada < CAMADAS; camada++) {
            var u = camada / (CAMADAS - 1); // 0 atras, 1 na frente
            var baseY = cy - Math.min(q.h * 0.16, 120) + u * Math.min(q.h * 0.30, 220);
            var amplitude = (6 + u * 16) * energia;
            var frequencia = 2.2 + camada * 0.9;
            var fase = t * velocidade * (0.8 + camada * 0.35) + camada * 1.9;
            // corpo da onda, translucido
            ctx.fillStyle = "rgba(" + rgb[0] + "," + rgb[1] + "," + rgb[2] + ","
              + (0.05 + u * 0.10).toFixed(3) + ")";
            ctx.beginPath();
            ctx.moveTo(x0, fundo);
            for (var px = 0; px <= largura; px += 8) {
              var s = px / largura;
              var envelope = Math.sin(s * Math.PI); // some nas pontas
              var y = baseY + Math.sin(s * frequencia * Math.PI * 2 - fase)
                * amplitude * envelope
                + Math.sin(s * frequencia * 5.1 + fase * 1.6) * amplitude * 0.25 * envelope;
              ctx.lineTo(x0 + px, y);
            }
            ctx.lineTo(x0 + largura, fundo);
            ctx.closePath();
            ctx.fill();
            // crista luminosa da onda
            ctx.strokeStyle = "rgba(" + clara[0] + "," + clara[1] + "," + clara[2] + ","
              + (0.18 + u * 0.5 + q.nivel * 0.3).toFixed(3) + ")";
            ctx.lineWidth = 1 + u * 1.6;
            ctx.beginPath();
            for (var px2 = 0; px2 <= largura; px2 += 8) {
              var s2 = px2 / largura;
              var envelope2 = Math.sin(s2 * Math.PI);
              var y2 = baseY + Math.sin(s2 * frequencia * Math.PI * 2 - fase)
                * amplitude * envelope2
                + Math.sin(s2 * frequencia * 5.1 + fase * 1.6) * amplitude * 0.25 * envelope2;
              if (px2 === 0) ctx.moveTo(x0 + px2, y2);
              else ctx.lineTo(x0 + px2, y2);
            }
            ctx.stroke();
          }
        },
      };
    },
  });
})();
