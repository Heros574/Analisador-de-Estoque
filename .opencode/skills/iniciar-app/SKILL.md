---
name: Iniciar Gestão de Estoque
description: "Inicia o app de Gestao de Estoque pelo executavel local, mantendo-o atualizado a partir do GitHub Releases. Use quando o usuario pedir para iniciar/abrir o app, atualizar o exe local ou checar a versao publicada."
---

# Iniciar Gestão de Estoque

Skill para abrir o aplicativo desktop e manter o executavel local atualizado.
A raiz do repositorio fica tres niveis acima desta skill (`../../../`).

## Workflow

1. **Ler a versao canonica**: verifique `VERSAO` em `../../../src/gestao_estoque/versao.py`
   (fonte unica da versao; `config.APP_VERSAO` deriva dela).
2. **Checar se o exe existe**: confirme que `../../../dist/GestaoEstoque/GestaoEstoque.exe` existe.
   Se nao existir, rode `python ../../../scripts/iniciar_app.py --atualizar-local`, que baixa
   a release publicada (zip + hash) e cria a pasta local; so fale em build
   (`pyinstaller estoque.spec`) se a verificacao de rede falhar.
3. **Atualizar o exe local (se houver versao nova)**:
   `python ../../../scripts/iniciar_app.py --atualizar-local`
   Isso baixa o zip da release, valida SHA-256, troca a pasta `dist/GestaoEstoque`
   e grava a nova versao em `src/gestao_estoque/versao.py`.
   Feche o aplicativo antes de atualizar: a troca dos arquivos e imediata.
4. **Iniciar o app**:
   `python ../../../scripts/iniciar_app.py`

## Erros comuns

- **Sem rede**: a verificacao falha de forma amigavel; use `--sem-verificar` para
  iniciar mesmo assim.
- **Hash divergente**: o pacote baixado e descartado; tente novamente ou use o
  instalador local.
- **Exe travado**: feche o aplicativo antes de atualizar; a troca e imediata.

## Nunca

- Nao edite planilhas em `data/samples/` ou `Testes_PLanilhas/`.
- Nao apague `dist/` sem backup.
- Nao mexa no banco do usuario em `%LOCALAPPDATA%`.