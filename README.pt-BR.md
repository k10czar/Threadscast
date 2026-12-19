# 🎧 Threadscast

**Leitura em voz alta (TTS) para Claude Code, OpenAI Codex e Markdown**

Ouça a resposta de um agente enquanto trabalha em outro projeto. O Threadscast reúne conversas locais, destaca o trecho narrado e mostra quais tarefas podem precisar da sua atenção.

[Baixar para Windows x64](https://github.com/k10czar/Threadscast/releases/latest) · [Site e guias em português](https://k10czar.github.io/Threadscast/pt-br/) · [Versões de teste](https://k10czar.github.io/Threadscast/pt-br/#preview) · [English](README.md) · [Privacidade](PRIVACY.md)

Quer acompanhar só o consumo? [Veja as cotas do Claude e do Codex](https://k10czar.github.io/Threadscast/pt-br/#usage) no widget flutuante do Windows, mesmo com a narração parada.

![Prévia do Threadscast 1.9.0 com prompts e respostas de exemplo, luzes de atividade e cotas restantes](docs/threadscast.webp)

## Como começar

1. Baixe o instalador da versão mais recente e abra o Threadscast no computador onde usa o Claude Code ou o Codex.
2. Em **Settings → Voice languages**, selecione português. Escolha o modelo em **Model** e a voz em **Voice**. Para ouvir em português brasileiro, experimente Faber no Piper ou Dora no Kokoro.
3. Escolha uma conversa na barra lateral. Clique no alto-falante para ouvir a resposta inteira ou em um parágrafo para começar dali.
4. Para ouvir um arquivo Markdown, clique no **+** de **Docs** e escolha o arquivo `.md`.

Na atualização, permita que o instalador feche o app. Se uma versão antiga continuar na bandeja do Windows, escolha **Quit** e tente novamente.

## Como acompanhar os agentes

| Indicador | Significado |
| --- | --- |
| 🟠 Laranja piscando | O agente está trabalhando. |
| 🔴 Vermelho piscando | O agente fez uma pergunta ou ficou três minutos sem atividade. Um comando demorado também pode causar esse aviso. |
| 🟢 Verde fixo | A última resposta terminou e você ainda não começou a ouvi-la. |
| ✓ no cartão | Você ouviu todos os trechos. O cartão fica com metade da saturação. |

A bolinha verde desaparece quando começa a tocar qualquer trecho da última resposta. Abrir a conversa ou ouvir só o seu pedido mantém a pendência.

O painel de uso mostra o saldo e os horários de renovação quando disponíveis. Ao minimizar o app, você pode acompanhar os limites pelo widget do Windows.

## Como encontrar uma conversa antiga

Pressione **R** para atualizar. Em **Settings → Threads**, escolha um intervalo de 1 hora a 7 dias. O padrão é de 24 horas desde a última interação, com até dez respostas por conversa. Documentos ficam visíveis independentemente da idade.

O app lê os históricos locais de `~/.claude/projects` e `~/.codex/sessions`. Conversas que só existem na nuvem não aparecem.

## Vozes e privacidade

Piper e Kokoro geram o áudio no computador e funcionam sem internet depois de baixar o modelo. A voz online do Microsoft Edge envia o texto escolhido à Microsoft. Consulte a [política de privacidade](PRIVACY.md) para saber o que o app salva localmente.

## Atalhos

| Tecla | Ação |
| --- | --- |
| Espaço / Esc | Pausar ou retomar / parar |
| J / K | Próximo cartão / cartão anterior |
| L | Ouvir o cartão no topo |
| + / − | Aumentar / diminuir a velocidade |
| R | Atualizar as conversas |

Ajuste a velocidade entre 0,5× e 3×. Em **Settings → Speed presets**, configure até oito velocidades e seus atalhos.

## Executar pelo navegador

Com Python 3.10 ou superior, execute estes comandos no terminal.

```sh
git clone https://github.com/k10czar/Threadscast.git
cd Threadscast
python narrate.py
```

Para integrar ao VS Code com **Ctrl+Alt+O**, consulte as [instruções de instalação](README.md#run-from-source-in-a-browser). O instalador da integração modifica os arquivos de tarefas e atalhos do usuário e cria cópias de segurança.

[Licença MIT](LICENSE)
