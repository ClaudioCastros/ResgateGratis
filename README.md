# Resgate Grátis

Resgata automaticamente os jogos grátis da **Steam**, **Epic Games**, **GOG** e **Amazon Luna**
(antigo Prime Gaming, para assinantes Prime). Roda discretamente quando
o PC liga (e todo dia num horário fixo) e avisa por notificação do Windows.

## Para quem vai usar

1. Baixe o `ResgateGratis-vX.Y.Z.zip` da **[versão mais recente](https://github.com/ClaudioCastros/ResgateGratis/releases/latest)**.
2. Extraia para uma pasta fixa (ex.: `Documentos\ResgateGratis`) e dê dois cliques em `ResgateGratis.exe`.
3. Siga o assistente: escolha as lojas, entre nas suas contas e deixe ligada a execução automática.

Se o Windows mostrar "O Windows protegeu o computador", clique em **Mais informações → Executar assim mesmo**.
O aviso aparece com qualquer programa novo sem assinatura paga. Detalhes em [`LEIA-ME.txt`](LEIA-ME.txt).

### Por que é seguro

- **O app nunca vê nem guarda sua senha.** Você entra no site oficial de cada loja, num perfil de
  navegador (Edge) exclusivo do app.
- Fica salva só a **sessão** ("lembrar de mim"), em `%LOCALAPPDATA%\ResgateGratis\perfil-navegador`, no seu PC.
- Nada é enviado para servidores que não sejam os das próprias lojas e, para o aviso de versão nova,
  a API pública do GitHub. Não há telemetria. Para saber se um jogo é erótico, o app procura o **título**
  do jogo nas APIs públicas da Steam e da GOG (sem login e sem dados seus).
- A Epic costuma pedir **captcha**: o app mostra a janela e você resolve. Ele nunca tenta burlar o captcha.
- Jogos de **temática adulta/erótica** só são resgatados se você confirmar (dá para mudar em Configurações).
- Automatizar o resgate pode não ser permitido pelos termos de uso de alguma loja. Use por sua conta.

## Como funciona

| Loja | Como encontra as ofertas | Como resgata |
|------|--------------------------|--------------|
| Steam | busca da loja com desconto de 100% | "Add to Account"; confirma na lista de itens da conta. DLC sem o jogo base é pulado |
| Epic | API pública de promoções | tela de idade → "Get" → captcha (você) → "Place Order"; confirma "In Library" |
| GOG | banner de giveaway na página inicial | "Add to library" no banner |
| Amazon Luna | cards de `luna.amazon.com/claims/home` | "Get game" na página do jogo. Amazon Games: vai para a biblioteca; GOG, Legacy etc.: mostra o **código** para ativar (fica no histórico); Epic: pode exigir vincular a conta uma vez |

- **Execução automática:** atalho minimizado na pasta Inicializar + tarefa diária (`schtasks`, padrão 13:30,
  logo depois da troca semanal da Epic). Nenhum dos dois exige administrador. Se o app mudar de pasta, os
  caminhos são corrigidos sozinhos na próxima execução.
- **Atualizações:** o app avisa sozinho (1 consulta por dia) e o menu tem **Verificar atualização**, que consulta
  o GitHub na hora e abre a página de download.
- **Notificações:** jogos resgatados (e códigos para ativar), captcha da Epic, jogo adulto esperando
  confirmação, conta a vincular na Luna, login expirado, falhas e versão nova.
- **Códigos de ativação** (Luna → GOG, Legacy etc.): ficam guardados em `codigos.json` com o prazo (lido da
  página da oferta) e o link de ativação. São lembrados no topo do menu, no fim de cada resgate e por notificação
  (que abre a página de ativação) até você ativar ou o prazo vencer. Códigos GOG são marcados como ativados
  sozinhos quando o jogo aparece na sua conta GOG; os outros, no menu (**Códigos para ativar → Já ativei**).
  O relatório para suporte tira os códigos dos logs. `resgategratis codigos` lista os pendentes.
- **Conteúdo adulto/erótico:** a Steam informa pelos descritores de conteúdo (ids 3 e 4: sexual
  adulto/frequente; o id 1, que The Witcher 3 e Cyberpunk 2077 têm, não conta). Para as outras lojas o título
  é procurado na Steam e na GOG (tag `NSFW`). Opções: perguntar (padrão), nunca resgatar ou resgatar sem
  perguntar. Quem recusa não é perguntado de novo. Rodando sozinho, o jogo fica esperando e chega uma notificação.
- Dados (no `.exe`): `%LOCALAPPDATA%\ResgateGratis\`, com `config.json`, `historico.json`, `logs\`, `capturas\`.
  Atualizar é só extrair o zip novo por cima: login e histórico são mantidos.

## Desenvolvimento

```bat
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
resgategratis                :: menu (abre o assistente na primeira vez)
resgategratis resgatar       :: verifica e resgata  (--simular, --mostrar, --lojas steam,epic)
resgategratis login [loja]   :: login guiado com detecção automática
resgategratis diagnostico    :: confere busca, sessão e botões de cada loja SEM resgatar
resgategratis status | historico | instalar | desinstalar | relatorio
.venv\Scripts\python -m pytest tests
```

Em desenvolvimento os dados ficam em `dados\`, não em `%LOCALAPPDATA%`, porque o Python da Microsoft Store
redireciona essas gravações para uma pasta oculta. O `config.toml` define padrões só para desenvolvimento.
As escolhas do menu (`dados\config.json`) têm prioridade sobre ele.

### Quando uma loja mudar o site

1. Rode `resgategratis diagnostico` (ou peça ao amigo o relatório gerado pelo menu).
2. A captura de tela mostra onde travou. Ajuste o seletor em `resgategratis/lojas/<loja>.py`.
3. Se mudou o formato da busca, atualize as fixtures em `tests/fixtures/` e rode os testes.

### Publicar uma versão

1. Atualize `__version__` em `resgategratis/__init__.py` e faça commit.
2. `git tag vX.Y.Z && git push origin main --tags`. O GitHub Actions roda os testes, gera o zip e o
   anexa ao Release.

O aviso de versão nova consulta `REPOSITORIO` em `resgategratis/atualizacao.py` pela API do GitHub
**sem login**. Por isso o repositório precisa ser **público**, senão nem o aviso nem o download funcionam.

Para gerar o zip localmente: `powershell -ExecutionPolicy Bypass -File build\build.ps1`, que gera
`dist\ResgateGratis-vX.Y.Z.zip` com cerca de 52 MB. Para refazer o ícone: `python build\gerar_icone.py`.
