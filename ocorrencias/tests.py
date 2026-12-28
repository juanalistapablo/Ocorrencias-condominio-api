from datetime import date
from decimal import Decimal
from rest_framework.test import APITestCase

from condominio.models import Apartamento, Bloco, Morador, Sindico
from .models import Ocorrencia


class TestOcorrencias(APITestCase):
    lista = "/api/ocorrencias/"

    def setUp(self):
        self.bloco = Bloco.objects.create(
            codigo="BL-A",
            nome="Bloco A",
            total_andares=15,
            possui_elevador=True,
        )
        self.apartamento = Apartamento.objects.create(
            bloco=self.bloco,
            numero="101A",
            andar=1,
            area_m2=Decimal("68.50"),
            taxa_condominio=Decimal("450.00"),
            ocupado=True,
        )
        self.morador = Morador.objects.create(
            apartamento=self.apartamento,
            nome="Ana Silva",
            cpf="111.222.333-44",
            email="ana@email.com",
            telefone="98999990001",
            data_entrada=date(2025, 1, 15),
            proprietario=True,
        )
        self.sindico = Sindico.objects.create(
            bloco=self.bloco,
            nome="Roberto Almeida",
            cpf="999.888.777-66",
            email="roberto@email.com",
            telefone="98988880001",
            inicio_mandato=date(2025, 1, 1),
            ativo=True,
        )
        self.dados = {
            "morador": self.morador.id,
            "apartamento": self.apartamento.id,
            "sindico": self.sindico.id,
            "tipo": "manutencao",
            "descricao": "A luz do corredor esta apagada.",
        }
        self.registro = Ocorrencia.objects.create(
            morador=self.morador,
            apartamento=self.apartamento,
            sindico=self.sindico,
            tipo="manutencao",
            descricao="A luz do corredor esta apagada.",
        )
        self.detalhe = f"{self.lista}{self.registro.pk}/"

    def test_crud(self):
        self.assertEqual(self.client.post(self.lista, self.dados).status_code, 201)
        self.assertEqual(self.client.get(self.lista).data["count"], 2)
        self.assertEqual(self.client.get(self.detalhe).status_code, 200)
        self.assertEqual(self.client.put(self.detalhe, {"tipo": "outro"}).status_code, 400)
        self.assertEqual(self.client.put(self.detalhe, self.dados).status_code, 200)

        retorno = self.client.patch(self.detalhe, {"status": "em_analise"})
        self.assertEqual(retorno.status_code, 200)
        self.assertEqual(retorno.data["apartamento"], self.apartamento.id)
        self.assertEqual(retorno.data["apartamento_numero"], "101A")

        self.assertEqual(self.client.delete(self.detalhe).status_code, 204)
        self.assertEqual(self.client.get(self.detalhe).status_code, 404)

    def test_campos_invalidos_e_fk_inexistente(self):
        for alteracao in (
            {"morador": 99999},
            {"apartamento": 99999},
            {"sindico": 99999},
            {"descricao": "123456789"},
            {"tipo": "elevador"},
            {"status": "resolvida"},
        ):
            with self.subTest(alteracao=alteracao):
                self.assertEqual(
                    self.client.patch(self.detalhe, alteracao).status_code, 400
                )

    def test_resolver(self):
        url = self.detalhe + "resolver/"
        for corpo in ({}, {"resposta": ""}):
            self.assertEqual(self.client.post(url, corpo).status_code, 400)

        self.registro.refresh_from_db()
        self.assertEqual(self.registro.status, "aberta")

        resposta = self.client.post(url, {"resposta": "Lampada trocada."})
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.data["status"], "resolvida")

        self.registro.refresh_from_db()
        self.assertEqual(self.registro.resposta, "Lampada trocada.")
        self.assertEqual(self.client.post(url, {"resposta": "Outra."}).status_code, 409)

    def test_filtros_busca_ordenacao_e_paginacao(self):
        for andar in range(2, 13):
            apto_extra = Apartamento.objects.create(
                bloco=self.bloco,
                numero=f"{andar}01A",
                andar=andar,
                area_m2=Decimal("68.50"),
                taxa_condominio=Decimal("450.00"),
                ocupado=True,
            )
            Ocorrencia.objects.create(
                morador=self.morador,
                apartamento=apto_extra,
                sindico=self.sindico,
                tipo="outro",
                descricao="Ocorrencia de teste para paginacao e ordenacao.",
            )

        for filtros, total in (
            ({"tipo": "outro"}, 11),
            ({"status": "resolvida"}, 0),
            ({"tipo": "manutencao", "status": "aberta"}, 1),
            ({"morador": self.morador.id}, 12),
            ({"apartamento": self.apartamento.id}, 1),
            ({"bloco": self.bloco.id}, 12),
            ({"sindico": self.sindico.id}, 12),
            ({"search": "inexistente"}, 0),
        ):
            with self.subTest(filtros=filtros):
                self.assertEqual(self.client.get(self.lista, filtros).data["count"], total)

        pagina = self.client.get(self.lista, {"ordering": "-apartamento__andar"}).data
        self.assertEqual(pagina["results"][0]["apartamento_andar"], 12)
        self.assertEqual(len(pagina["results"]), 10)
        self.assertEqual(len(self.client.get(self.lista, {"page": 2}).data["results"]), 2)

    def test_exclusao_morador_com_ocorrencia_retorna_409(self):
        resp = self.client.delete(f"/api/moradores/{self.morador.id}/")
        self.assertEqual(resp.status_code, 409)
        self.assertIn("detail", resp.data)

    def test_resumo_e_verbo_invalido(self):
        url = self.lista + "resumo/"
        self.assertEqual(
            self.client.get(url).data,
            {
                "total": 1,
                "por_status": {"aberta": 1, "em_analise": 0, "resolvida": 0},
                "por_tipo": {
                    "barulho": 0,
                    "manutencao": 1,
                    "seguranca": 0,
                    "outro": 0,
                },
                "por_bloco": [{"bloco": "BL-A", "total": 1}],
            },
        )
        self.assertEqual(self.client.post(url, {}).status_code, 405)