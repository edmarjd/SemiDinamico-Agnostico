"""
Modelo de contexto semi-dinâmico do rANS (Python).

Mesma ideia da versão em C (adapt.h):
  - o contexto de um símbolo é o PRÓXIMO símbolo do lote (0 no último);
  - cada contexto tem a sua probabilidade c0 / PRECISION de sair o símbolo 0;
  - AGNÓSTICO: o primeiro lote usa uma probabilidade PRÉ-FIXADA (P0_PRE_NUM /
    P0_PRE_DEN, padrão 9/10 = 90% de 0s, igual nos dois contextos). Ela não é estimada do
    plano, não é procurada e não vai no cabeçalho;
  - depois de cada lote (n blocos), as probabilidades são reestimadas só com os
    símbolos desse lote. O decoder repete a mesma conta com os símbolos que acabou
    de decodificar, então as probabilidades seguintes não precisam ser transmitidas.
"""

NUM_CONTEXTS_1D = 2  # contexto = próximo símbolo (0 ou 1)

PRECISION_BITS = 5  # bits de precisão de cada probabilidade
PRECISION = 1 << PRECISION_BITS  # 32 = soma das frequências [c0, c1]

# Probabilidade pré-fixada do primeiro lote: P(0 | ctx) = P0_PRE_NUM / P0_PRE_DEN.
# Mesma regra de adapt.h (adapt_f0_prefixado). Encoder e decoder usam o mesmo valor.
P0_PRE_NUM = 9
P0_PRE_DEN = 10


def c0_prefixado():
    """c0 do primeiro lote (1 .. PRECISION-1), arredondado como no adapt.h."""
    c0 = (2 * P0_PRE_NUM * PRECISION + P0_PRE_DEN) // (2 * P0_PRE_DEN)
    return max(1, min(PRECISION - 1, c0))


def contar_lote(symbols, start, end):
    """Conta as ocorrências em symbols[start:end]: counts[ctx][símbolo].

    O contexto de symbols[i] é symbols[i + 1] dentro do lote, e 0 no último símbolo.
    """
    counts = [[0, 0] for _ in range(NUM_CONTEXTS_1D)]
    for i in range(start, end):
        ctx = symbols[i + 1] if i + 1 < end else 0
        counts[ctx][symbols[i]] += 1
    return counts


def estimar_c0(n0, n1, anterior):
    """Estima c0 (1 .. PRECISION-1) a partir das contagens de 0 e de 1 de um contexto.

    c0 = arredonda(PRECISION * (n0 + 0,5) / (n0 + n1 + 1)), em inteiros, igual ao
    adapt.h. Sem nenhuma ocorrência, mantém o valor anterior.
    """
    n = n0 + n1
    if n == 0:
        return anterior
    x = (2 * n0 + 1) * PRECISION
    y = 2 * n + 2
    c0 = (2 * x + y) // (2 * y)
    return max(1, min(PRECISION - 1, c0))


class ContextModel:
    def __init__(self, num_contexts=NUM_CONTEXTS_1D):
        self.num_contexts = num_contexts
        self._c0 = [c0_prefixado()] * num_contexts  # primeiro lote: pré-fixada

    # ------------------------------------------------------------------
    # Probabilidades
    # ------------------------------------------------------------------

    def get_counts(self, ctx):
        """Devolve [c0, c1] do contexto, para uso no rANS."""
        return [self._c0[ctx], PRECISION - self._c0[ctx]]

    def atualizar_lote(self, counts):
        """Reestima as probabilidades com as contagens do lote que acabou.

        Devolve quantas probabilidades mudaram.
        """
        mudancas = 0
        for c in range(self.num_contexts):
            novo = estimar_c0(counts[c][0], counts[c][1], self._c0[c])
            if novo != self._c0[c]:
                self._c0[c] = novo
                mudancas += 1
        return mudancas

    # ------------------------------------------------------------------
    # Cabeçalho: nenhuma probabilidade é transmitida (versão agnóstica)
    # ------------------------------------------------------------------

    def header_overhead_bits(self):
        """Bits de probabilidade no cabeçalho: 0 (a inicial é pré-fixada)."""
        return 0

    def padding_bits(self):
        """Bits que completam o cabeçalho até um número inteiro de bytes."""
        return (-self.header_overhead_bits()) % 8
