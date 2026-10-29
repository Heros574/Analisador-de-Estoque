"""Atualização automática do aplicativo (verificar, baixar, validar, instalar).

Fluxo: o app lê um ``manifest.json`` publicado num canal (GitHub Releases,
pasta de rede ou qualquer URL/caminho), compara a versão com
``config.APP_VERSAO``, baixa o pacote ``.zip``, valida o SHA-256, faz backup do
banco e entrega a troca de arquivos a um script externo que espera o app
fechar, substitui a pasta do executável e reabre — com rollback automático se a
nova versão não confirmar a inicialização.

Os dados do usuário ficam em ``%LOCALAPPDATA%\\EstoqueDesktop`` e nunca são
tocados pela troca do executável.
"""
