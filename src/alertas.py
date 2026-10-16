"""Mensagens padrão enviadas aos jogadores pelo botão de envelope da página do jogador.

Para editar um texto, mexa só aqui. "assunto" é o título da mensagem e "texto" é o corpo.
"""

ASSUNTO_ALERTA = "Alerta - Regras de conduta"
ASSUNTO_DENUNCIA = "Denúncia bem-sucedida - Regras de conduta"

ALERTAS = [
    {
        "chave": "denuncia_ok",
        "nome": "Denúncia bem-sucedida",
        "assunto": ASSUNTO_DENUNCIA,
        "texto": """Olá! Tudo certo?

Recentemente você realizou uma denúncia que resultou na punição de um ou mais jogadores que infringiram as nossas Regras de Conduta.

Agradecemos por contribuir ativamente para manter a Gamers Club como um ambiente mais justo, saudável e livre de comportamentos tóxicos.

Sua colaboração faz a diferença!""",
    },
    {
        "chave": "denuncia_ok_smurfs",
        "nome": "Denúncia bem-sucedida (smurfs)",
        "assunto": ASSUNTO_DENUNCIA,
        "texto": """Olá! Tudo certo?

Recentemente você realizou uma denúncia que resultou na punição de um ou mais jogadores que infringiram as nossas Regras de Conduta.

Agradecemos por contribuir ativamente para manter a Gamers Club como um ambiente mais justo, saudável e livre para todos os jogadores!

Sua colaboração faz a diferença!""",
    },
    {
        "chave": "padrao",
        "nome": "Alerta padrão",
        "assunto": ASSUNTO_ALERTA,
        "texto": """Olá! Tudo bem?

Você foi reportado recentemente, porém achamos melhor te alertar antes de aplicarmos uma punição. Apenas desta vez.

Ao jogar dentro da plataforma é preciso que você esteja ciente de nossas regras de conduta, pedimos para que você tome mais cuidado com as palavras e atitudes tomadas aqui dentro da plataforma.

Lembrando, isso é apenas um alerta e nós não passaremos mais informações sobre a denúncia.

Quaisquer punições futuras acarretarão em cartões e/ou punições mais severas.
Qualquer coisa estamos a disposição.""",
    },
    {
        "chave": "toxicidade_reportante",
        "nome": "Toxicidade por parte do reportante",
        "assunto": ASSUNTO_ALERTA,
        "texto": """Olá! Tudo bem?

Recebemos uma denúncia de sua parte e percebemos que houve um certo tom provocativo, porém achamos melhor te alertar antes de aplicarmos uma punição!

Ao jogar dentro da plataforma é preciso que você esteja ciente de nossas regras de conduta, pedimos para que você tome mais cuidado com as palavras usadas aqui dentro da plataforma.

Lembrando, isso é apenas um alerta e nós não passaremos mais informações sobre a denúncia, mas se notarmos que o comportamento retorna, você receberá uma punição!

Nunca "responda à altura", e sempre apenas realize as denúncias!

Qualquer coisa estamos a disposição.""",
    },
    {
        "chave": "toxicidade_antijogo",
        "nome": "Toxicidade por antijogo",
        "assunto": ASSUNTO_ALERTA,
        "texto": """Olá! Tudo bem?

Você foi reportado recentemente, porém achamos melhor te alertar antes de aplicarmos uma punição. Apenas desta vez.

Ao jogar dentro da plataforma é preciso que você esteja ciente de nossas Regras de Conduta, pedimos para que você tome mais cuidado com atitudes tomadas e formas de jogo adotadas aqui dentro da plataforma.

Lembrando, isso é apenas um alerta e nós não passaremos mais informações sobre a denúncia.
Quaisquer punições futuras acarretarão em cartões e/ou punições mais severas.

Caso tenha dúvidas, estamos à disposição.""",
    },
    {
        "chave": "falta_comunicacao",
        "nome": "Falta de comunicação",
        "assunto": ASSUNTO_ALERTA,
        "texto": """Olá! Tudo bem?

Você foi reportado recentemente, porém achamos melhor te alertar antes de aplicarmos uma punição. Apenas desta vez.

Ao jogar dentro da plataforma é preciso que você esteja ciente de nossas regras de conduta, pedimos para que você tome mais cuidado! O CS2 é um jogo em equipe e a comunicação é uma parte essencial dele!

Mesmo optando por silenciar os teammates, ainda precisa haver uma comunicação clara e objetiva, seja ela por meios escritos, rádio ou pings.

Lembrando, isso é apenas um alerta e nós não passaremos mais informações sobre a denúncia.
Quaisquer punições futuras acarretarão em cartões e/ou punições mais severas.

Qualquer coisa estamos a disposição.""",
    },
    {
        "chave": "votekick",
        "nome": "Votekick indevido",
        "assunto": ASSUNTO_ALERTA,
        "texto": """Olá! Tudo bem?

Você foi reportado recentemente por uso indevido da funcionalidade de .votekick, e optamos por te alertar antes de aplicar qualquer punição. Apenas desta vez.

De acordo com as Regras de Conduta da Gamers Club, utilizar o votekick para expulsar um jogador sem um motivo válido pode resultar em punições.

Toda vez que essa função é usada, o jogador expulso conta com a possibilidade de denunciar a situação para que nossa equipe avalie se a expulsão foi realmente justificada ou não. Atitudes abusivas podem acarretar em cartões ou penalizações mais severas.

Lembre-se: o .votekick é uma ferramenta séria, feita para situações específicas, como comportamento tóxico ou antijogo e nunca deve ser usada por brincadeira, por antipatia ou como forma de prejudicar outros jogadores.

Este é apenas um alerta. Não enviaremos mais detalhes sobre a denúncia.

Caso tenha dúvidas, estamos à disposição.""",
    },
    {
        "chave": "complete_votekick",
        "nome": "Complete após votekick",
        "assunto": ASSUNTO_ALERTA,
        "texto": """Olá! Tudo bem?

Identificamos uma ocorrência em que você aceitou completar uma partida da qual havia sido expulso por meio do comando ".votekick". Com isso, sua equipe acabou jogando em desvantagem, pois não era mais possível o seu reingresso ao servidor.

Essa prática pode ser considerada conduta de má-fé, pois explora o funcionamento do fluxo de acesso à partida e prejudica diretamente a experiência dos demais jogadores.

Evite reincidências desse tipo de comportamento. Novas ocorrências poderão acarretar em punições por meio do sistema de cartões da plataforma, conforme análise da administração.

Caso considere uma expulsão injusta, solicitamos que aguarde o término da partida e realize o report diretamente em nosso canal oficial de denúncias:
gamersclub.com.br/report

Este é apenas um alerta. Não enviaremos mais detalhes sobre a ocorrência.
Caso tenha dúvidas, estamos à disposição.""",
    },
    {
        "chave": "fuga_round_faca",
        "nome": "Fuga do combate no round faca",
        "assunto": ASSUNTO_ALERTA,
        "texto": """Olá! Tudo bem?

Recebemos uma denúncia relacionada à sua conduta em um round faca, e optamos por te alertar antes de aplicar qualquer punição. Apenas desta vez.

É necessário que todos os jogadores participem ativamente do round faca, pois é através dele que se define o lado em que cada equipe começará jogando. Fugir do combate ou evitar o confronto de forma proposital prejudica a dinâmica da partida e pode resultar em punições.

Pedimos que, nas próximas partidas, você jogue o round faca de maneira justa e participativa.

Este é apenas um alerta. Não enviaremos mais detalhes sobre a denúncia.

Caso você identifique outros jogadores evitando o combate no round faca, você pode reportá-los utilizando o formulário de toxicidade.

Qualquer dúvida, estamos à disposição.""",
    },
    {
        "chave": "avatar_nick",
        "nome": "Avatar/nick inapropriado",
        "assunto": ASSUNTO_ALERTA,
        "texto": """Olá! Tudo bem?

Identificamos o uso de conteúdo impróprio em seu perfil da Gamers Club, como nick, imagem, texto ou informações de personalização que vão contra as nossas Regras de Conduta.

Lembramos que os perfis são uma extensão da identidade dos jogadores na plataforma, e devem ser utilizados com respeito, responsabilidade e bom senso.

Evite reincidências desse tipo de conduta, pois novas ocorrências acarretarão em punições mais severas.

Este é apenas um alerta. Caso tenha dúvidas, estamos à disposição.""",
    },
    {
        "chave": "denuncia_falsa",
        "nome": "Denúncia falsa",
        "assunto": ASSUNTO_ALERTA,
        "texto": """Olá! Tudo bem?

Recebemos uma denúncia sua relacionada a supostas instabilidades ou bugs no servidor da partida. Após análise detalhada, constatamos que as informações enviadas eram improcedentes e não correspondiam aos dados reais da partida.

Lembramos que denúncias falsas com o objetivo de obter devolução de pontos ou qualquer benefício indevido violam diretamente as Regras de Conduta da Gamers Club e prejudicam toda a comunidade.

Pedimos que, nas próximas vezes, denuncie apenas situações reais.
Este é apenas um alerta. A reincidência desse tipo de comportamento irá resultar em punições mais severas.

Caso tenha dúvidas, estamos à disposição.""",
    },
    {
        "chave": "canais_atendimento",
        "nome": "Uso indevido dos canais de atendimento",
        "assunto": ASSUNTO_ALERTA,
        "texto": """Olá! Tudo bem?

Identificamos uma utilização inadequada dos canais de atendimento da Gamers Club e optamos por te alertar antes de aplicar qualquer punição. Apenas desta vez.

Nossa equipe de suporte está à disposição para esclarecer dúvidas, receber sugestões e auxiliar sempre que necessário. No entanto, é fundamental que os canais de atendimento sejam utilizados de forma respeitosa e responsável.

Não são permitidas condutas como desrespeitar, insultar, ameaçar ou hostilizar membros da equipe de suporte, bem como a abertura ou reabertura insistente de chamados sobre assuntos que já tenham sido analisados e recebido uma decisão definitiva.

Lembrando, este é apenas um alerta e não passaremos mais informações sobre a ocorrência.

A reincidência desse tipo de comportamento poderá resultar no encerramento automático de novos chamados relacionados ao mesmo assunto e, conforme a gravidade da conduta, em punições aplicadas à conta, incluindo suspensão temporária ou encerramento definitivo do acesso à plataforma.

Caso tenha dúvidas, estamos à disposição.""",
    },
    {
        "chave": "chat_partida",
        "nome": "Uso indevido do chat da partida",
        "assunto": ASSUNTO_ALERTA,
        "texto": """Olá! Tudo bem?

Você foi reportado recentemente por utilizar de forma inadequada o chat geral da partida, porém achamos melhor te alertar antes de aplicarmos uma punição. Apenas desta vez.

O chat da partida deve ser utilizado de forma responsável. Ofensas que ultrapassem os limites da provocação saudável e a divulgação intencional de informações que prejudiquem seus aliados não são permitidas.

Pedimos que, nas próximas partidas, tenha mais cuidado com as mensagens enviadas no chat e evite utilizá-lo de forma que prejudique a experiência ou o andamento da partida para os demais jogadores.

Lembrando, este é apenas um alerta e não passaremos mais informações sobre a ocorrência. Quaisquer reincidências poderão acarretar em cartões e/ou punições mais severas.

Caso tenha dúvidas, estamos à disposição.""",
    },
]

# Texto que vai na observação do jogador, depois do link do print: "<link> - <rótulo>"
ROTULOS_OBSERVACAO = {
    "denuncia_ok": "Denúncia bem-sucedida",
    "denuncia_ok_smurfs": "Denúncia bem-sucedida (smurfs)",
    "padrao": "Alerta padrão",
    "toxicidade_reportante": "Alerta toxicidade (reportante)",
    "toxicidade_antijogo": "Alerta antijogo",
    "falta_comunicacao": "Alerta falta de comunicação",
    "votekick": "Alerta votekick indevido",
    "complete_votekick": "Alerta complete após votekick",
    "fuga_round_faca": "Alerta fuga do round faca",
    "avatar_nick": "Alerta avatar/nick inapropriado",
    "denuncia_falsa": "Alerta denúncia falsa",
    "canais_atendimento": "Alerta uso indevido dos canais",
    "chat_partida": "Alerta uso indevido do chat da partida",
}
