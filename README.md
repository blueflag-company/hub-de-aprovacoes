# Hub de Aprovações

Página da BLUEFLAG que roda no seu computador, em http://localhost:4747. O Claude publica ali uma análise ou entrega grande, você clica no ponto que quer comentar, desenha por cima com o mouse, marca as opções que aprova e aperta **Enviar**. A conversa recebe tudo de uma vez, em texto.

## Instalar

Cole isto em uma conversa do Claude Code:

> Instale o Hub de Aprovações da BLUEFLAG no meu computador, seguindo o README de https://github.com/blueflag-company/hub-de-aprovacoes. No fim, publique o modelo como exemplo e me mande o link da página.

Precisa de Python 3.9 ou mais novo. Não precisa de conta no GitHub.

- **Seus dados ficam com você.** Análises e comentários são gravados só na pasta `dados`, no seu computador. O hub não envia nada para fora, só baixa a versão nova.
- **Atualização com o seu ok.** De hora em hora o hub só confere se há versão nova e avisa na página inicial. Quem instala é você, com `python hub.py atualizar` ou colando no Claude o pedido que aparece ali. A versão de antes fica em `anterior`.
- **Mudança no hub.** Não edite a sua cópia, porque a próxima atualização troca os arquivos. Abra um pull request aqui: depois de aprovado, chega para todo mundo.

---

## Para o Claude: instalação

1. Pasta de instalação: `.claude/hub-de-aprovacoes`, dentro da pasta do usuário. Se já existir com `hub.py`, só rode `python hub.py atualizar`.
2. Baixe https://github.com/blueflag-company/hub-de-aprovacoes/archive/refs/heads/main.zip e coloque o conteúdo direto nessa pasta, sem a subpasta do zip. No Mac, use `python3` no lugar de `python`.
3. Rode `python hub.py atualizar` e depois `python hub.py publicar --pasta "EXEMPLO" --chat "EXEMPLO" --titulo "Modelo de análise" --mensagem "Este é um item de exemplo. Aqui em cima fica o que o Claude escreveu sobre a entrega; ao lado, responda a ele." modelo.html`. O comando sobe a página e devolve o link: abra ou mande para a pessoa.
4. Mostre à pessoa esta linha e, com o ok dela, acrescente ao `CLAUDE.md` da pasta `.claude` do usuário, para todas as conversas saberem usar:

   `- Análise ou entrega grande, que eu precise comentar em vários pontos, vai para o Hub de Aprovações (http://localhost:4747). Como usar: README.md em .claude/hub-de-aprovacoes, na minha pasta de usuário.`

5. Quando a pessoa terminar de ver o exemplo, tire com `python hub.py apagar ID`.

## Para o Claude: uso

`python hub.py -h` traz todos os comandos.

1. Copie `modelo.html`, troque o conteúdo e apague as seções que não usar. **O visual é sempre o do modelo**: todas as classes estão em `fixo/analise.css`. Não crie estilo, cor, fonte ou layout novo.
2. `publicar --pasta "PASTA NO CLAUDE" --chat "TÍTULO DA CONVERSA NO CLAUDE" --titulo "Página inicial: três opções de título" --mensagem mensagem.md pagina.html`. **A mensagem é obrigatória**: tudo o que você escreveria no chat sobre a entrega (o que fez, o que mudou, o que decidiu sozinho, o que falta, o que precisa da pessoa). Ela aparece no topo do item, com um campo ao lado para a pessoa responder, que chega como `resposta à sua mensagem:`. No chat, mande só o link e uma linha. Aceita parágrafos, listas com `-`, `**negrito**` e links `https`. As imagens citadas no HTML vão junto. Mesmo título na mesma conversa vira versão nova. No fim, o comando traz o **link do item**. Com o aplicativo do Board instalado e Aprovações ligada, ele termina em `/abrir#...` e leva a pessoa direto ao item no aplicativo. Mande sempre o link que o comando der.
3. `esperar --chat "NOME DA CONVERSA"` em segundo plano. Termina quando a pessoa aperta Enviar e traz os comentários de todos os blocos da conversa.
   Cada comentário vem em uma linha: `número [onde | "trecho clicado"] texto`. Em imagem, o trecho é a posição do clique: `imagem x35% y62%` (x da esquerda, y do topo). Leia por aqui, sem abrir a página no navegador.
   Se a pessoa riscou o layout, vem também `desenho N [onde] imagem.png`, o layout com o desenho por cima. **Abra cada imagem** antes de responder (a da página inteira, só se precisar), com `"desenho=..."`.
4. **Antes de responder ou publicar, leia tudo o que a pessoa enviou, e deixe o `esperar` rodando de novo em seguida**: ela pode comentar depois de aprovar. O hub avisa quando há algo não lido. Depois, `responder ID "1=o que foi feito" "geral=..."`. **Pergunta da pessoa se responde no comentário, ou em um item novo só com ela; nunca publicando a página inteira de novo.** Versão nova, só se a peça mudou: o hub recusa enquanto houver comentário sem resposta.
5. **Dúvida ou decisão nova vai em um item novo**, com outro `--titulo` e só o que falta decidir. Nunca volte ao item que a pessoa já respondeu, nem repita o que ela já aprovou ou escolheu. O hub recusa essa publicação, a página idêntica à anterior e o `pedir-ok` de algo já respondido; `--mesmo-item` é só para peça refeita que ela precisa aprovar inteira de novo.

### Como nomear

A pessoa compara o hub com a barra lateral do Claude e, meses depois, procura no Histórico só pelos nomes. Por isso os três têm regra, e o hub não publica fora dela:

- **`--pasta`: a pasta ou o projeto em que a conversa aparece no Claude da pessoa**, com o nome igual ao de lá. Nunca o assunto da entrega. Se há níveis, separe com ` / `.
- **`--chat`: o título da conversa no Claude**, igual ao de lá, inteiro. Um só para tudo o que você publicar; assunto novo é item novo, não conversa nova.
- **`--titulo`: o que está ali para ver ou decidir**, para quem lê só a lista: a peça ou o lugar + o que é. Certo: "Página de baixar o aplicativo: layout novo", "Rodapé do site: três alturas". Errado: "Layout", "Ajustes", "Peças novas", "Opções de copy".

Para saber os dois primeiros no aplicativo do Claude, use a ferramenta `get_session` com `self`: `title` é a conversa, e o último nome de `cwd` é a pasta. Se a pessoa agrupou as conversas em seções, vale o nome da seção. Sem a ferramenta, pergunte a ela.

A conversa mudou de nome ou de lugar no Claude: `python hub.py nomear --chat "NOME DE HOJE" --nome "TÍTULO NOVO" --pasta "PASTA NOVA"`. Muda só o que aparece: itens, comentários e links continuam, e o nome antigo segue valendo nos comandos. Publicou com dois nomes por engano: `nomear --chat "NOME ERRADO" --junto "NOME CERTO"`.

Regras:

- Um bloco por análise. Pergunta simples ou uma prévia só continua no chat.
- **Cada pergunta se explica sozinha.** A pessoa não lembra da conversa nem de um texto que você mandou no chat, por mais recente que seja. Escreva como se ela visse o assunto pela primeira vez: **o que é** (sem apelido interno nem termo que só você usou), **onde aparece**, **como está hoje**, **o que muda com cada opção** e a sua sugestão com o motivo. E **mostre**, ao lado da pergunta: print da tela ou da peça, com o ponto marcado, ou link que abre direto no lugar (`https`; caminho de pasta não abre no hub). Citou uma lista ("as oito fotos", "os ícones", "estas propostas")? Mostre todos os itens dela. Antes de publicar, leia só a página: dá para responder sem abrir mais nada?
- **O hub recusa pergunta sem contexto**: menos de 120 caracteres de explicação, ou sem print nem link na mesma parte da página. Não contorne com texto de enchimento ou imagem solta. `data-so-texto` na seção dispensa o print só quando a escolha é entre textos que já estão inteiros ali, como opções de frase.
- `data-ref="Seção > Item"` em cada trecho, para saber onde o comentário caiu.
- Caixinha: `class="op" data-grupo="Assunto" data-op="Opção"`, com `data-rec` na recomendada. `data-todos` em um botão marca todas as recomendadas.
- Correção só visual: `--trocar`, que mantém a versão e o horário. O que a pessoa já respondeu continua valendo; pergunta nova em item já enviado o hub recusa, porque vai em item novo. Bloco superado: `consulta ID`.
- **Só avisa quando precisa da pessoa.** Depois que ela respondeu, versão nova sem escolha em aberto e resposta que conta o que foi feito não avisam: o item fica em respondidos como "Claude atualizou" ou "Claude respondeu". Conte no chat o que mudou, com o link. Só a resposta com pergunta aparece como "Novidade para ver", sem número. O que ela precisa ver ou decidir vai em um item novo. Abrir e ver o item já tira o aviso, e ela também pode marcar como lido: isso não é aprovação, e a conversa não é avisada. Se você precisa do ok dela, publique com `--pede-ok` ou rode `pedir-ok ID`.
- **Enviou, fechou.** Quando a pessoa aperta Enviar, o item não volta a cobrar, mesmo com escolha sem marcar: ela comentou ou resolveu aquilo em outro lugar. O hub diz a você o que ficou `sem marcar`. Confira os comentários e o que ela falou no chat; se ainda houver dúvida, publique **um item novo só com ela**, com o contexto. Só a versão nova de um item reprovado volta a cobrar.
- **Resposta do item**: quatro botões sempre à vista na barra: Tudo aprovado, Resto aprovado, Reprovado e Observação. Um clique marca, e só segue quando a pessoa aperta Enviar. Chega na linha `resposta:` e vale só para aquele item. Reprovado: não siga com a versão, e a próxima volta a cobrar. Observação: não aprovou nem reprovou.
- **Desenhar**: caneta, marca-texto, seta, retângulo, círculo e borracha, com cor, espessura e suavização. Segurar parado no fim do traço deixa a linha reta, e as pontas podem ser arrastadas até o envio. Shift trava o ângulo.
- **Exportar PDF:** o botão no topo do item aberto grava um PDF na pasta Downloads, com o nome do item. Leva o layout, as escolhas marcadas, os desenhos e os comentários, que abrem como notas no leitor de PDF e também vêm em lista no fim. As respostas da conversa não vão. Precisa do Chrome ou do Edge no computador.
- **Resto aprovado**: a pessoa aprova o que não comentou. Vale para o item inteiro e chega na linha `O que não foi comentado:`. Com "está ok", o ok vale: a sua resposta e a próxima versão, com os ajustes, não cobram de novo, nem com `--pede-ok`. Se você mudou algo além do que ela comentou, avise e rode `pedir-ok ID`. Com "não está ok", a próxima versão volta a cobrar.
- **Editar e reenviar**: a pessoa pode corrigir o que já enviou. Se a conversa ainda não leu, o texto só é trocado. Se já leu, chega como `CORREÇÃO, vale só este texto: ... (substitui: "...")`: siga o novo e desfaça o que veio do antigo.
- **Ver depois** (ícone de relógio) é lembrete da pessoa: o relógio aparece ao passar o mouse na linha e, depois de marcado, fica à vista. O item fica cinza, com o número cinza, continua esperando e a conversa não é avisada.
- **Vídeo:** use `<video src="arquivo.mp4">`, com pelo menos 360 px de largura na página; o arquivo vai junto, como as imagens. O hub põe os controles embaixo (tocar, linha do tempo, quadro a quadro) e a pessoa comenta em um momento: clicando na imagem, ou em "Comentar aqui", sem apontar lugar. Chega como `vídeo 0:07,43 x35% y62%`, em minutos, segundos e centésimos; com mais de um vídeo na página, `vídeo 2 de 3, 0:07,43`, na ordem em que aparecem.
- No clique normal, a imagem cresce de leve com o mouse em cima e abre maior no clique. Publique a imagem em tamanho bom.
- **Nunca publique versão nova enquanto a pessoa responde.** Se acontecer, o hub guarda a versão, avisa em `AVISO` e só a põe no ar quando ela enviar ou pedir. Não publique de novo: rode `esperar`.
- **Modo escuro** (ícone de sol ou lua no topo, ao lado da lâmpada): as páginas feitas com o modelo escurecem junto. Página com cor própria, no estilo ou no desenho, aparece sempre como foi feita. Imagem não muda.
- `apagar` recusa item com resposta não enviada. Tudo o que a pessoa faz fica em `dados/ID/historico.jsonl`, para recuperar.
- **Histórico e espaço** (no menu): o hub guarda tudo até a pessoa apagar. A tela mostra o peso de cada conversa, sugere o que limpar, abre a pasta e apaga, para a lixeira do hub (dá para restaurar) ou de vez. "Apagar todos os históricos" deixa o que ainda está em aberto, a não ser que a pessoa marque para apagar também. Se um comando responder `não existe`, a pessoa pode ter apagado o item: pergunte antes de publicar de novo.
- Cada conversa só publica, troca ou apaga os próprios blocos.
- Envio, exclusão e publicação continuam pedindo o ok da pessoa no chat.

## Para quem encaixa o hub em outro programa

- `http://localhost:4747/#encaixe&tema=claro&margem=40` abre sem menu, logo e caminho. `tema` é `claro` ou `escuro`; `margem` é a distância da borda, em pixels, e pode faltar. Com `&conversa=ID` e `&item=ID` abre direto ali; com `&pagina=historico`, no Histórico e espaço. O endereço acompanha a pessoa, e mudar o endereço muda a tela. Encaixado, usa a letra Suisse Intl se ela estiver instalada no computador; ela é paga e não vem com o hub, que sem ela usa a Inter.
- `GET /conversas` devolve `[{"id","nome","espera"}]`: as conversas e quantos itens esperam resposta, sem nada do conteúdo. Só responde ao próprio computador, e nenhum outro site consegue ler.

## Créditos

Fonte Inter, sob a SIL Open Font License (`fixo/Inter-OFL.txt`). O logo e a marca BLUEFLAG são da BLUEFLAG.
