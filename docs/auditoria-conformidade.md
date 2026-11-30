# Auditoria de conformidade final ([A20], issue #53)

Confere, item por item, o código contra:

- os requisitos do `README.md` (RNF-01 a RNF-12, RF-01 a RF-17 e RN-01 a RN-11);
- os casos de uso UC1 a UC3, com o fluxo e as extensões citados nas issues de origem;
- os documentos da Iteração 3 em `docs/iteracao-3/`: o mapeamento `Classes-bike-rent.pdf`, o diagrama de classes de projeto, os dois statecharts e os padrões State e Strategy.

Feita sobre a branch `feat/issue-A20`, que parte de `feat/issue-B18-B20` (PR #111). Esta auditoria **não altera código**: o que ficou parcial ou não cumprido está listado aqui.

**Status:** **cumprido** = implementado e coberto por teste ou medição. **Parcial** = falta uma parte do texto do requisito. **Não cumprido** = não implementado.
Os testes são citados como `arquivo::teste`, todos em `tests/`.

## Resumo

| Grupo | Itens | Cumprido | Parcial | Não cumprido |
|---|---|---|---|---|
| RNF | 12 | 11 | 1 (RNF-05) | 0 |
| RF | 17 | 15 | 2 (RF-01, RF-12) | 0 |
| RN | 11 | 11 | 0 | 0 |
| Casos de uso (fluxos e extensões) | 17 | 17 | 0 | 0 |
| Documentos da Iteração 3 | 8 | 7 | 1 (classe `ConsultaEstacoes`) | 0 |

Itens parciais, com detalhes na seção "Itens parciais":

1. **RF-01:** falta o login social. Só há e-mail e senha.
2. **RF-12:** a corrida é cobrada sempre no cartão de crédito. O débito só é usado na compra de pacotes.
3. **RNF-05:** existe o `GET /health`, mas a disponibilidade de 99% não foi medida e não há monitoramento.
4. **Diagrama de classes:** o «serviço» `ConsultaEstacoes` é um módulo com funções, não uma classe.

Pendência conhecida, que não é falha de requisito: a suíte inteira ainda não roda com `PERSISTENCIA=postgres` (#63, ver o fim do documento).

## Comparação com a auditoria anterior

A tabela da auditoria anterior à Iteração 3 não está no repositório nem nas issues. A comparação usa a lista "Fica para a iteração 3" da issue [A1]:

| Deixado para a Iteração 3 | Situação agora |
|---|---|
| PIX (RF-11) | cumprido (C13/C14; confirmação de demonstração) |
| Redistribuição de frota (RF-16, RN-10) | cumprido (#29) |
| Rota recomendada (RF-05) | cumprido com provedor simulado (#59) |
| Login social (RF-01) | **continua não feito** (parcial) |
| Banco relacional (RNF-12) | cumprido (PostgreSQL + Alembic, A16 a A19) |
| Metas de desempenho (RNF-05, RNF-07) | RNF-07 cumprido (medido, C18); **RNF-05 parcial** |

## 1. Requisitos não funcionais

| Item | Status | Arquivo e classe no código | Teste que cobre |
|---|---|---|---|
| RNF-01 Câmera do QR em < 3 s, 1 toque após o login | cumprido | `apresentacao/frontend/js/util.js` (`acaoAtalhoQr`), `js/ciclista.js`, `index.html` | `front/util.test.mjs` "acaoAtalhoQr"; medição manual na #55 (< 3 s) |
| RNF-02 Front responsivo | cumprido | `apresentacao/frontend/style.css` (4 `@media`), `<meta viewport>` nos dois HTML | sem teste automático; verificação manual |
| RNF-03 Retorno visual em cada etapa | cumprido | `index.html` e `js/ciclista.js` ("Aguardando liberação da trava", "Corrida em andamento" com cronômetro, "Custo estimado", tela "Devolução confirmada e recibo") | `test_contrato_front.py::test_erros_que_a_tela_de_corrida_trata`, `front/util.test.mjs` "duracao"; verificação manual |
| RNF-04 Tempo pelo relógio do servidor | cumprido | `dominio/locacao/locacao.py` (`Locacao.data_hora_inicio`, `segundos_decorridos`), `dominio/tempo.py` (`agora`) | `test_locacao_andamento.py::test_chamadas_seguidas_refletem_o_relogio_do_servidor`, `::test_duracao_calculada_no_servidor_sem_pacote` |
| RNF-05 Disponibilidade de 99% | **parcial** | `apresentacao/saude.py` (`GET /health`); pool com `pre_ping` em `postgres/conexao.py` | `test_saude_e_seguranca.py::test_health_responde_200_sem_token`, `test_postgres_infra.py::test_pool_configuravel_e_com_pre_ping` |
| RNF-06 QR e início da corrida em < 500 ms | cumprido | `scripts/carga/` (Locust); resultados em `scripts/carga/RESULTADOS.md` | `test_desempenho.py::test_rnf06_e_rnf07` (`-m desempenho`): p95 do QR 59 ms (memória) e 230 ms (PostgreSQL) |
| RNF-07 ≥ 100 req/s sem lentidão | cumprido | idem | `test_desempenho.py::test_rnf06_e_rnf07`: cerca de 127 req/s nas duas implementações, 0 erros |
| RNF-08 Token com expiração e senha com hash | cumprido | `dominio/usuario/service.py` (`create_access_token`, 60 min, HS256), `servicos_tecnicos/seguranca.py` (bcrypt) | `test_saude_e_seguranca.py::test_token_expirado_e_401`, `test_rbac.py::test_tokens_ruins_dao_401`, `test_tipos_a23.py::test_token_expira_em_utc` |
| RNF-09 Sem número completo nem CVV no banco | cumprido | `servicos_tecnicos/pagamentos/tokenizador.py`, `dominio/pagamento/cartao.py` (`Cartao`: token e 4 dígitos) | `test_postgres_usuarios.py::test_nenhum_numero_completo_nem_cvv_no_esquema`, `test_comprovante.py::test_nunca_expoe_numero_completo` |
| RNF-10 Não alugar bicicleta com problema relatado | cumprido | `dominio/bicicleta/estados_bicicleta.py` (`EmManutencao.apta_para_locacao` = False), `dominio/locacao/service.py` | `test_iniciar_loc.py::test_bicicleta_inapta`, `test_avaria.py::test_reporte_no_encerramento_bloqueia_a_bicicleta` |
| RNF-11 Python 3.11+ e FastAPI | cumprido | `main.py` (FastAPI), `requirements.txt`; ambiente com Python 3.14.3 | a suíte inteira roda com FastAPI `TestClient` |
| RNF-12 Banco relacional | cumprido | `servicos_tecnicos/banco_de_dados/postgres/` (SQLAlchemy Core), `migracoes/versions/0001` a `0006` (Alembic), `fabrica.py` (`PERSISTENCIA`) | `test_postgres_*.py`, `contrato_repositorios/` (26 testes × 2 implementações); a suíte inteira em PostgreSQL é a pendência #63 |

## 2. Requisitos funcionais

| Item | Status | Arquivo e classe no código | Teste que cobre |
|---|---|---|---|
| RF-01 Cadastro e autenticação, CPF e contato | **parcial** | `dominio/usuario/service.py` (`register_user`, `cpf_valido`), `dominio/usuario/usuario.py` (`Usuario.autenticar`), `apresentacao/webclient.py` (`/register`, `/login`). **Sem login social** | `test_cadastro.py` (9 testes), `test_rbac.py::test_schema_exige_nome_email_valido_e_senha_minima`, `test_tamanhos_a24.py::test_api_devolve_422_no_cadastro_do_ciclista` |
| RF-02 RBAC: ciclista, operador e administrador | cumprido | `dominio/usuario/service.py` (`requer_papel`), `apresentacao/adminweb.py` (`somente_admin`, `somente_operador`, `equipe`) | `test_rbac.py` (11 testes), `test_contrato_front.py::test_o_que_cada_papel_nao_pode_fazer_na_gestao` |
| RF-03 Cadastrar, consultar e remover cartões tokenizados | cumprido | `dominio/pagamento/service.py` (`vincular_cartao`, `listar_cartoes`, `remover_cartao`), `Usuario.adicionar_cartao/remover_cartao` | `test_cartoes_usuario.py`, `test_contrato_front.py::test_remover_cartao`, `contrato_repositorios/test_usuario_cartao.py` |
| RF-04 Mapa com bicicletas prontas e vagas livres | cumprido | `dominio/estacao/disponibilidade.py` (`listar_estacoes`), `js/ciclista.js` (mapa Leaflet, atualização a cada 20 s e no botão) | `test_estacao_disponibilidade.py::test_lista_com_disponibilidade_endereco_e_status`, `test_contrato_front.py::test_estacoes_publicas_trazem_coordenadas_para_o_mapa` |
| RF-05 Endereço, rota recomendada e status da estação | cumprido (rota simulada) | `disponibilidade.rota_ate_estacao`, `servicos_tecnicos/mapas/rota.py` (`ProvedorRota`, `ProvedorRotaSimulado`), `Mapas.rota` | `test_rota.py` (11 testes), `test_contrato_front.py::test_rota_ate_a_estacao_para_o_mapa` |
| RF-06 Validar o QR e a aptidão da bicicleta | cumprido | `dominio/bicicleta/service.py` (`validar_qr`), `apresentacao/webclient.py` (`POST /qr/validar`) | `test_validar_qr.py` (4 testes), `test_bicicleta.py::test_get_by_qr_ignora_espacos_e_quebra_de_linha_do_leitor` |
| RF-07 Destravar e iniciar a contagem após a confirmação mecânica | cumprido (trava simulada) | `dominio/locacao/service.py` (`iniciar_locacao`), `servicos_tecnicos/iot/interface.py` (`TravaInteligente`), `iot/mock.py` | `test_iniciar_loc.py::test_sucesso`, `::test_falha_da_trava_nao_cria_locacao`, `test_iot.py` |
| RF-08 Duração, origem, bicicleta e custo estimado | cumprido | `GET /webclient/locacoes/ativa`, `dominio/locacao/service.py` | `test_locacao_andamento.py` (6 testes) |
| RF-09 Encerrar no travamento em estação autorizada e calcular o valor | cumprido (trava simulada) | `dominio/locacao/service.py` (`encerrar_locacao`), `Locacao.encerrar_locacao`, `apresentacao/iot.py` (`POST /iot/travamento`) | `test_encerrar_locacao.py` (9 testes) |
| RF-10 Pacote de minutos creditado após o pagamento | cumprido | `dominio/pacote/service.py` (`PacoteService.comprar_pacote`), `PacoteMinutos.ativar` | `test_pacote_service.py::test_compra_aprovada_ativa_e_credita_saldo`, `::test_compra_recusada_deixa_pacote_inativo_e_sem_saldo`, `test_pix_pacotes.py::test_confirmar_pix_aprova_pagamento_e_ativa_pacote` |
| RF-11 PIX dinâmico e status em tempo real | cumprido (PIX simulado) | `PagamentoPix.gerar_codigo`, `PagamentoService.confirmar_pix/atualizar_status_pix`, `apresentacao/pix.py`, `js/ciclista.js` (consulta a cada 3 s e contagem) | `test_pix_pacotes.py` (9 testes), `test_contrato_front_b.py::test_tela_pix_tem_qr_codigo_contagem_e_confirmacao_de_demonstracao` |
| RF-12 Cobrança automática no crédito ou débito ao fim da corrida | **parcial** | `PagamentoService.cobrar_corrida` (sempre `CARTAO_CREDITO`), `locacao/service.encerrar_locacao` | `test_encerrar_locacao.py::test_pacote_abate_parte_e_cobra_excedente`, `test_metodos_pagamento.py::test_corrida_continua_cobrada_no_credito` |
| RF-13 Comprovante com tempo, trajeto, tarifa e método | cumprido | `dominio/comprovante/comprovante_viagem.py` (`gerar_extrato_formatado`, `forma_de_pagamento`), `comprovante/service.py` | `test_comprovante.py` (13 testes) |
| RF-14 Avaria no encerramento, bicicleta Em Manutenção | cumprido | `dominio/avaria/service.py`, `ReporteAvaria`, `Bicicleta.enviar_para_manutencao` | `test_avaria.py::test_reporte_no_encerramento_bloqueia_a_bicicleta`, `test_contrato_front.py::test_avaria_no_encerramento_e_resolucao_pelo_operador` |
| RF-15 Status manual de bicicletas e estações | cumprido | `PATCH /adminweb/bicicletas/{id}/status` e `/estacoes/{id}/status`, `Bicicleta.alterar_status_manual`, `Estacao.set_status` | `test_status_manual.py`, `test_postgres_frota.py::test_status_manual_da_estacao_persiste_e_gera_auditoria` |
| RF-16 Redistribuição em lote | cumprido | `dominio/redistribuicao/redistribuicao_frota.py` (`RedistribuicaoFrota`), `redistribuicao/service.py`, `RepositorioRedistribuicao.transacao` | `test_redistribuicao.py` (25 testes), `test_postgres_transacao.py` |
| RF-17 Receita, ociosidade, quebras e pico por estação | cumprido | `dominio/relatorio/relatorio_analitico.py` (`RelatorioAnalitico.consolidar_metricas`), `postgres/repositorio_relatorio.py` (SQL agregado) | `test_relatorio.py`, `test_relatorio_analitico.py::test_memoria_e_postgres_dao_o_mesmo_relatorio`, `test_relatorio_frota.py`, `test_fuso_local.py` |

## 3. Regras de negócio

| Item | Status | Arquivo e classe no código | Teste que cobre |
|---|---|---|---|
| RN-01 Início só com o QR validado | cumprido | `locacao/service.iniciar_locacao` (busca pelo QR antes da trava) | `test_iniciar_loc.py::test_qr_inexistente`, `::test_bicicleta_inapta` |
| RN-02 Fim só com o travamento em estação autorizada | cumprido | `locacao/service.encerrar_locacao`, `Estacao.exigir_operacional/exigir_vaga_livre` | `test_encerrar_locacao.py::test_travamento_nao_confirmado_mantem_corrida`, `::test_destino_bloqueada`, `::test_destino_lotada_sugere_proximas_e_nao_toca_na_trava` |
| RN-03 Disponibilidade em tempo real | cumprido | `Estacao.vagas_disponiveis` (derivado), `disponibilidade.listar_estacoes` (calculado a cada consulta) | `test_estacao.py::test_so_conta_como_disponivel_a_bicicleta_alugavel`, `test_encerrar_locacao.py::test_sucesso_devolve_bike_e_atualiza_vagas`, `test_listas_e_derivadas.py::test_vagas_disponiveis_e_derivado` |
| RN-04 Por minuto fracionado ou pelo pacote | cumprido | `Locacao.calcular_valor_trajeto`, `abater_saldo_pacote`, `dominio/locacao/tarifa.py` | `test_encerrar_locacao.py::test_pacote_cobre_tudo_nao_cobra`, `test_tipos_a23.py::test_tarifa_zero_e_decimal` |
| RN-05 Excedente do pacote no cartão | cumprido | `PacoteService.abater_minutos`, `encerrar_locacao` | `test_encerrar_locacao.py::test_pacote_abate_parte_e_cobra_excedente`, `test_pacote_service.py::test_abate_atravessa_pacotes_e_desativa_o_zerado` |
| RN-06 Cartão de crédito para alugar | cumprido | `locacao/service._exigir_cartao_de_credito` (antes da trava) | `test_iniciar_loc.py::test_sem_cartao`, `::test_so_cartao_de_debito_recusa_antes_da_trava` |
| RN-07 Só PIX, crédito ou débito | cumprido | `PagamentoService.metodos` (três estratégias), `TipoPagamento` | `test_metodos_pagamento.py::test_service_tem_uma_estrategia_para_cada_tipo`, `::test_tipo_sem_estrategia_devolve_400` |
| RN-08 Comprovante logo após o travamento | cumprido | `encerrar_locacao` gera o `ComprovanteViagem` | `test_comprovante.py::test_comprovante_gerado_ao_encerrar` |
| RN-09 Bloqueio preventivo após avaria | cumprido | `Bicicleta.enviar_para_manutencao`, `EmManutencao.liberar_apos_reparo` | `test_avaria.py::test_bike_com_avaria_nao_pode_ser_liberada_a_mao`, `::test_resolver_com_outra_avaria_pendente_nao_libera` |
| RN-10 Só o operador redistribui, sem cobrança | cumprido | `adminweb.redistribuir_bicicletas` (`somente_operador`), `RedistribuicaoService` (não cria pagamento) | `test_redistribuicao.py::test_post_so_o_operador_pode`, `::test_service_mover_nao_gera_evento_de_auditoria` |
| RN-11 Relatórios só para o administrador | cumprido | `adminweb.gerar_relatorio` (`somente_admin`) | `test_relatorio.py::test_relatorios_so_para_administrador`, `test_relatorio_frota.py::test_so_o_administrador_ve_o_relatorio_com_o_novo_bloco` |

## 4. Casos de uso

O fluxo e as extensões são os citados nas issues [A1], [A3], [A5], [A6], [B1] a [B6], [B11] e [B12].

| Item | Status | Arquivo e classe no código | Teste que cobre |
|---|---|---|---|
| UC1: fluxo principal (QR, corrida, devolução, comprovante) | cumprido | `webclient.py`, `locacao/service.py`, `js/ciclista.js` | `test_contrato_front.py::test_corrida_completa_do_qr_ao_comprovante`, `test_postgres_locacao.py::test_corrida_inteira_pela_api_no_postgres` |
| UC1: pré-condição (cartão de crédito) | cumprido | `_exigir_cartao_de_credito` | `test_iniciar_loc.py::test_sem_cartao_mantem_a_mensagem_e_nao_aciona_a_trava` |
| UC1 3a: QR inexistente (404, nova leitura) | cumprido | `bicicleta/service.validar_qr` | `test_validar_qr.py::test_qr_inexistente` |
| UC1 3b: bicicleta inapta, com sugestões na estação | cumprido | `webclient.validar_qr` | `test_validar_qr.py::test_inapta_sugere_outras_da_mesma_estacao` |
| UC1 4-5a: trava não abre (timeout ou falha) | cumprido | `iot/mock.py` (`IOT_MODO`), `iniciar_locacao` | `test_iot.py::test_forcar_timeout`, `test_iniciar_loc.py::test_falha_da_trava_nao_cria_locacao` |
| UC1 *a: celular perde a conexão | cumprido | `GET /locacoes/ativa` e `js/ciclista.js` (`sincronizarCorrida` a cada 10 s) | `test_locacao_andamento.py::test_chamadas_seguidas_refletem_o_relogio_do_servidor` |
| UC1 7a: destino lotado ou bloqueado, com sugestões | cumprido | `disponibilidade.proximas_com_vaga`, `encerrar_locacao` | `test_encerrar_locacao.py::test_destino_lotada_sugere_proximas_e_nao_toca_na_trava`, `test_contrato_front.py::test_devolucao_em_estacao_lotada_traz_sugestoes` |
| UC1 9-10a: pacote cobre tudo ou parte | cumprido | `encerrar_locacao`, `PacoteService.abater_minutos` | `test_encerrar_locacao.py::test_pacote_cobre_tudo_nao_cobra`, `::test_pacote_abate_parte_e_cobra_excedente` |
| UC1 11a: avaria no encerramento | cumprido | `avaria/service.py` | `test_avaria.py::test_reporte_no_encerramento_bloqueia_a_bicicleta` |
| UC1: requisito especial de usabilidade (1 toque) | cumprido | `util.acaoAtalhoQr` | `front/util.test.mjs`; medição manual (#55) |
| UC2: fluxo principal (status manual) | cumprido | `adminweb.py`, `Bicicleta.alterar_status_manual`, `js/gestao.js` | `test_status_manual.py`, `test_contrato_front.py::test_listas_e_alteracoes_de_status_da_gestao` |
| UC2: pós-condição 3 (evento de auditoria) | cumprido | `dominio/auditoria/service.py`, `EventoAuditoria` (toda troca de estado, A26) | `test_auditoria_transicoes.py` (17 testes) |
| UC2 4a: bicicleta em uso, bloqueio agendado | cumprido | `EmUso.pedir_status_manual` (`bloqueio_pendente`), `EmUso.finalizar_uso` | `test_status_manual.py::test_bloquear_em_corrida_so_agenda`, `::test_fim_da_corrida_com_bloqueio_agendado_vai_para_manutencao`, `test_encerrar_locacao.py::test_bloqueio_pendente_manda_para_manutencao` |
| UC2: papéis (administrador e operador; ciclista 403) | cumprido | `equipe` em `adminweb.py` | `test_status_manual.py::test_status_de_bicicleta_e_estacao_sao_para_a_equipe` |
| UC3: fluxo principal (relatório) | cumprido | `GET /adminweb/relatorios`, `RelatorioAnalitico` | `test_relatorio.py::test_outubro_inteiro_sem_filtro_de_estacao`, `test_contrato_front.py::test_relatorio_tem_todos_os_campos_que_a_tela_mostra` |
| UC3 3a: filtros de período e estação | cumprido | `relatorio/service.py` | `test_relatorio.py::test_estacao_a`, `::test_so_inicio`, `::test_um_unico_dia_inclui_o_dia_inteiro` |
| UC3: período sem dados devolve zeros; só o administrador acessa | cumprido | `relatorio/service.py`, `somente_admin` | `test_relatorio.py::test_periodo_sem_nenhum_dado_devolve_zeros`, `::test_relatorios_so_para_administrador` |

## 5. Documentos da Iteração 3

| Item | Status | Arquivo e classe no código | Teste que cobre |
|---|---|---|---|
| Mapeamento OO-relacional (`Classes-bike-rent.pdf`): 12 tabelas, colunas, tipos e tamanhos | cumprido | `postgres/tabelas.py`, `migracoes/versions/`, `dominio/tamanhos.py` | `test_postgres_usuarios.py`, `test_postgres_frota.py` e `test_postgres_locacao.py::test_colunas_tipos_e_tamanhos_iguais_ao_pdf`; `::test_chaves_*` |
| Mapeamento: `REDISTRIBUICAO_ITEM` com chave composta | cumprido | `tabelas.py` (tabela `redistribuicao_item`) | `test_postgres_frota.py::test_redistribuicao_gravada_com_um_item_por_bicicleta` |
| Mapeamento: {xor} de `PAGAMENTO` e unicidade de e-mail e CPF | cumprido | `ck_pagamento_corrida_ou_pacote`, `uq_usuario_*`; a versão em memória segue as mesmas regras (#61) | `test_postgres_usuarios.py::test_pagamento_com_locacao_e_pacote_ou_sem_nenhum_e_recusado_pelo_banco`, `contrato_repositorios/test_corridas_e_pagamentos.py::test_pagamento_e_de_uma_corrida_ou_de_um_pacote` |
| Diagrama de classes: classes, atributos e métodos | **parcial** | todas as classes e os 59 nomes de método do diagrama existem no código; **`ConsultaEstacoes` é o módulo `dominio/estacao/disponibilidade.py`, não uma classe** | `test_repositorios.py::test_classes_de_dominio_nao_importam_repositorios`, `test_redistribuicao.py::test_construtor_do_diagrama_guarda_operador_origem_e_destino`, `test_relatorio_analitico.py::test_construtor_do_diagrama_e_atributos` |
| Diagrama: atributos derivados (/) como `ColecaoConsultavel` | cumprido | `dominio/consultas.py`, `consultas_memoria.py`, `postgres/consultas.py` | `test_listas_e_derivadas.py::test_os_10_derivados_devolvem_colecao_consultavel`, `test_postgres_locacao.py::test_os_10_derivados_respondem_por_sql` |
| Statechart da Bicicleta | cumprido | `dominio/bicicleta/estados_bicicleta.py`, `Bicicleta` | `test_estados_bicicleta.py`, `test_status_manual.py`, `test_auditoria_transicoes.py`, `test_postgres_frota.py::test_transicao_do_state_depois_de_recarregar` |
| Statechart do Pagamento | cumprido | `dominio/pagamento/pagamento.py` (`aprovar`, `recusar`, `cancelar`, `verificar_status_pix`) | `test_pagamento_transicoes.py` (17 testes) |
| Padrão State | cumprido | `EstadoBicicleta` (abstrata), `Disponivel`, `EmUso`, `EmManutencao`, `Bloqueada` | `test_estados_bicicleta.py::test_estado_bicicleta_nao_pode_ser_instanciada`, `::test_estados_concretos_continuam_instanciaveis_com_o_mesmo_status` |
| Padrão Strategy | cumprido | `MetodoPagamento`, `_PagamentoCartao`, `PagamentoCartaoCredito`, `PagamentoCartaoDebito`, `PagamentoPix`, `GatewayCobranca`, `PagamentoService.metodos` | `test_metodos_pagamento.py::test_service_chama_processar_da_estrategia_do_tipo_sem_if`, `::test_metodo_pagamento_e_uma_interface_abstrata` |

(O resumo conta oito linhas: as três de mapeamento contam como uma só.)

## Itens parciais

1. **RF-01 (login social).** O cadastro e a autenticação por e-mail e senha estão completos, com validação de CPF e telefone. Não há login social (Google ou outro provedor OAuth). A [A1] já deixava esse item para a Iteração 3, e nenhuma issue da iteração o implementou.
2. **RF-12 (débito na corrida).** O fim da corrida cobra o excedente automaticamente, mas sempre no cartão de crédito (`PagamentoService.cobrar_corrida`). O cartão de débito só é usado na compra de pacotes. Essa escolha é coerente com a RN-06, que exige crédito para alugar, mas o texto do RF-12 diz "crédito ou débito".
3. **RNF-05 (99% de disponibilidade).** O código tem `GET /health` e pool com `pre_ping`, mas a meta não foi medida. Também não existem implantação, monitoramento ou reinício automático no repositório. A meta depende de onde o sistema for implantado.
4. **Diagrama de classes (`ConsultaEstacoes`).** O diagrama desenha um «serviço» `ConsultaEstacoes` com `listar_estacoes` e `proximas_com_vaga`. O código tem essas funções, com os mesmos nomes e parâmetros, em `dominio/estacao/disponibilidade.py`, mas como funções de módulo, sem classe.

**Serviços externos simulados**, previstos no escopo e marcados "cumprido" nas tabelas:

- a trava inteligente (`servicos_tecnicos/iot/mock.py`);
- o gateway de cartão (`servicos_tecnicos/pagamentos/gateway.py`);
- a confirmação do PIX (`POST /pix/confirmacao`, de demonstração);
- o provedor de rota (`ProvedorRotaSimulado`, linha reta pela Haversine).

Os quatro ficam atrás de interfaces (`TravaInteligente`, `GatewayCobranca`, `ProvedorRota`) e podem ser trocados por serviços reais sem mudar o domínio.

## Acréscimos do código ao diagrama de classes

O que o código tem e o diagrama de classes de projeto não mostra. O diagrama **não muda**, porque está em `docs/iteracao-3/`. Esta lista registra a diferença.

**a) Domínio**

- `dominio/consultas.py`, `ProvedorDeConsultas` e `colecao()`: respondem pelos atributos derivados (/) sem o domínio importar o banco. A `ColecaoConsultavel` está no diagrama.
- `dominio/tempo.py` (`agora()`, `como_utc()`, `no_fuso_local()`, `hoje_local()`): data e hora em UTC; dia e hora do calendário de Brasília para o pico e a validade do cartão.
- `dominio/dinheiro.py` (`dinheiro()`): valores em `Decimal` com 2 casas, como as colunas NUMERIC(10,2).
- `dominio/tamanhos.py`: os tamanhos VARCHAR e CHAR do mapeamento num lugar só (A24).
- `Cartao.vencido()`: a regra de validade fica no próprio cartão.
- `Usuario._registrar_pacote()`, `PacoteMinutos._registrar_pagamento()`, `Locacao._registrar_pagamento()`, `Locacao._registrar_comprovante()` e `Pagamento._registrar_comprovante()`: mantêm as listas guardadas a partir dos construtores das filhas (A21).
- `PacoteMinutos.usuario` e `atualizar_situacao()`: o dono do pacote, o vencimento e o saldo zerado.
- `Pagamento.locacao` e `Pagamento.pacote`: o lado "um" das associações {xor}.
- `Locacao`: `usuario`, `bicicleta`, `estacao_origem`, `estacao_destino`, `segundos_decorridos()`, `minutos_decorridos()`, `minutos_iniciados()`, `valor_por_minutos()`, `VALOR_BASE` e `VALOR_POR_MINUTO` são as associações e a tarifa (RN-04) que o diagrama descreve em nota.
- `Locacao.ultimo_pagamento()` e `tem_cobranca_pendente()`: a situação do pagamento no histórico (B14).
- **`ComprovanteViagem.forma_de_pagamento()` e `pago_com_pacote`, com o auxiliar `_reais()`:** o método de pagamento e os valores do extrato do RF-13 (#79).
- `Bicicleta.estacao` e `estacao_id`: o espelho de `Estacao.bicicletas`.
- `Estacao`: `exigir_operacional()`, `exigir_vaga_livre()`, `adicionar_bicicleta()`, `quantidade_bicicletas_disponiveis()`, `distancia_ate_em_metros()`, `latitude` e `longitude` são as regras da RN-03 e o acesso à `Geolocalizacao`.
- `RedistribuicaoFrota`: `operador`, `estacao_origem`, `estacao_destino` e `executada` são as associações do construtor e o controle de "já executada".
- `RelatorioAnalitico`: o detalhamento que a tela mostra e a fonte dos números, em memória ou SQL (RF-17).
  - Atributos: `receita_corridas`, `receita_pacotes`, `total_locacoes`, `bicicletas_total`, `bicicletas_ociosas`, `total_avarias`, `horarios_pico`, `frota_por_status`, `avarias_pendentes`, `inicio`, `fim` e `estacao_id`.
  - Classes em `relatorio_analitico.py`: `FonteDeMetricas`, `NumerosDoPeriodo`, `ContagemPorHora` e `HorarioDePico`.

**b) Serviços**

- `PagamentoService.atualizar_status_pix()`, `confirmar_pix()`, `relogio` e `validade_minutos_pix`: a confirmação e o vencimento do PIX (C13).
- `PacoteService.comprar_pacote(…, tipo)`, `listar_pacotes_com_status()` e `obter_pagamento_do_pacote()`: a escolha do método e o status do PIX (C13/C14).
- `RedistribuicaoService` (`dominio/redistribuicao/service.py`), da HU 1.
- `locacao_service.listar_historico()` e o DTO `HistoricoCorrida` (B14).
- `rota_ate_estacao()` em `dominio/estacao/disponibilidade.py` e o DTO `RotaEstacao` (B16).

**c) Serviços técnicos**

- `ProvedorRota`, `ProvedorRotaSimulado` e `Rota` (`servicos_tecnicos/mapas/rota.py`), mais `Mapas.rota()` e `Mapas.__init__(provedor_rota)`: a rota, com provedor trocável.
- Os repositórios (`repositorios.py`): as interfaces `Repositorio*`, as implementações em memória e em PostgreSQL e a fábrica `Repositorios`/`PERSISTENCIA` (A13, A16).
- Métodos de repositório que o diagrama não desenha:
  - `RepositorioLocacao.list_by_usuario()`;
  - `RepositorioUsuario.get_by_id()`;
  - `RepositorioRedistribuicao.transacao()` (A18);
  - `RepositorioRelatorio` (A19).
- **Regras de contrato comuns às duas implementações (#61):**
  - Constantes `EMAIL_JA_CADASTRADO`, `CPF_JA_CADASTRADO` e `CORRIDA_OU_PACOTE` em `repositorios.py`.
  - Memória: `RepositorioUsuarioMemoria.salvar` recusa e-mail ou CPF repetido e `RepositorioPagamentoMemoria.salvar` recusa pagamento sem corrida e sem pacote, ou com os dois. Os dois casos dão o mesmo 400 do PostgreSQL.
  - PostgreSQL: `_restricao()` e `RepositorioPagamentoPostgres.salvar` traduzem a violação de `ck_pagamento_corrida_ou_pacote` para esse 400.
  - Os testes de contrato ficam em `tests/contrato_repositorios/`, com a fixture `impl` (memória e PostgreSQL) e `Implementacao.recarregar()`.
- `MapaDeIdentidade` e `CarregadorDeUsuarios`: um objeto por linha, com as associações preservadas.
- `ColecaoSQL`/`ConsultasPostgres` e `ColecaoEmMemoria`/`ConsultasMemoria`: as duas implementações das 10 coleções derivadas.
- `unidade_de_trabalho()`, `ao_desfazer()` e o pool (`postgres/conexao.py`).

**d) API**

- Os schemas Pydantic que não são DTOs do diagrama, como `RelatorioAnaliticoPublic`, `RedistribuicaoCreate`/`Public`, `PagamentoPacoteResponse`, `HistoricoCorrida` e `RotaEstacao`.
- `GET /health` (`apresentacao/saude.py`), para o RNF-05.

## Divergências entre documentos

Quando os documentos divergem entre si, o código segue o mapeamento (`Classes-bike-rent.pdf`, lado da tabela).

1. **`Cartao.validade`.**
   - O diagrama de classes diz `validade: str` ("formato MM/AA").
   - No mapeamento, a classe tem `str` e a coluna é `VALIDADE DATE`.
   - O código usa `date` no domínio e no banco, e MM/AA só na API (`test_tipos_a23.py::test_validade_e_date_no_dominio_e_mm_aa_na_api`).
2. **Valores em dinheiro.**
   - O diagrama e o lado das classes do mapeamento dizem `float` (`Pagamento.valor`, `Locacao.valor_total`, `ComprovanteViagem.tarifa_aplicada`, `ItemCatalogo.preco`).
   - As colunas são `NUMERIC(10,2)`.
   - O código usa `Decimal` com 2 casas (`dominio/dinheiro.py`), e a API continua devolvendo número JSON (`test_tipos_a23.py::test_api_continua_devolvendo_numero_json`).
3. **`ConsultaEstacoes`.** O diagrama desenha uma classe; o código tem funções de módulo (item 4 de "Itens parciais").
4. **Nota da `RedistribuicaoFrota`.** O diagrama diz "Implementação prevista na iteração 3 (HU 1, issue #29)". A implementação já foi feita (#29, fechada).
5. **Status do item no `README`.** O glossário fala em "Disponível, Em Uso, Em Manutenção ou Bloqueada". O código e o diagrama usam os nomes dos enums (`DISPONIVEL`, `EM_USO`, `EM_MANUTENCAO`, `BLOQUEADA`). Nos dois o significado é o mesmo.

## Pendências conhecidas

1. **#63 [B20]: suíte inteira com `PERSISTENCIA=postgres`.** Fica para uma sequência própria, feita arquivo por arquivo. Motivo:
   - 30 arquivos de teste usam a memória diretamente (`memoria.*` ou os módulos `repository_*`).
   - 38 asserts em 8 arquivos leem `memoria.*` direto e precisariam ser reescritos pelos repositórios:

     | Arquivo | Asserts |
     |---|---|
     | `test_repositorios` | 10 |
     | `test_cartoes_usuario` | 10 |
     | `test_redistribuicao` | 6 |
     | `test_tipos_a23` | 4 |
     | `test_iniciar_loc` | 4 |
     | `test_avaria` | 2 |
     | `test_tamanhos_a24` | 1 |
     | `test_postgres_infra` | 1 |

   - Alguns testes são, por natureza, da implementação em memória.
   - A preparação de vários testes depende de chaves estrangeiras que o PostgreSQL exige e a memória não.

   A paridade entre memória e PostgreSQL já está coberta no nível dos repositórios. Os testes de contrato da #61 (PR #111) rodam os mesmos 26 testes nas duas implementações. Os fluxos principais pela API também rodam no PostgreSQL: `test_corrida_inteira_pela_api_no_postgres`, `test_fluxo_da_gestao_pela_api_no_postgres`, `test_ciclista_cartao_e_pacote_pela_api_no_postgres` e `test_historico_pela_api_no_postgres`.

   Por isso fica em aberto o critério da #53 "suíte completa passando nas duas implementações": hoje ela passa inteira em memória e, no PostgreSQL, nas partes listadas acima.
