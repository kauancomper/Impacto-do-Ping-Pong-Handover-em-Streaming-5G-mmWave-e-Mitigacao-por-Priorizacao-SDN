# Patch no módulo EvalVid do ns-3

Estes quatro arquivos (`evalvid-client.{cc,h}` e `evalvid-server.{cc,h}`) são o módulo EvalVid para ns-3 que já vem na imagem `vitordrsilva/ns3-adaptado:completo`, **com cinco mudanças mínimas** marcadas com o comentário `PATCH`. Autoria original: Billy Pinheiro e Saulo da Mata (cabeçalho dos arquivos), licença **GNU GPL v2**. Eles são copiados sobre `evalvid/model/` do ns-3 pelo `Dockerfile`.

## Por que o patch

O cliente EvalVid envia **um único datagrama UDP** de pedido para o servidor começar a transmitir. Em mmWave com handovers, o pedido pode se perder (enlace de subida fraco ou interrupção de handover) e o vídeo nunca começa: no cenário deste trabalho, isso acontecia em várias sessões.

## O que muda

| Arquivo | Mudança |
|---|---|
| `evalvid-client.h` | novo membro `bool m_gotData{false}` |
| `evalvid-client.cc` (`Send`) | enquanto nenhum dado de vídeo chegou, reagenda o pedido a cada 200 ms |
| `evalvid-client.cc` (`HandleRead`) | marca `m_gotData = true` ao receber o primeiro pacote |
| `evalvid-server.h` | novo membro `bool m_started{false}` |
| `evalvid-server.cc` (`HandleRead`) | ignora pedidos repetidos depois que a transmissão começou (sem isso, cada repetição iniciaria uma nova cadeia de envio e duplicaria o fluxo) |

Para ver exatamente o que mudou: `grep -n PATCH *.cc *.h`.
