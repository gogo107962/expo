"""가벼운 Unigram(SentencePiece) 토크나이저 — multilingual-e5-small(XLM-R 어휘)의 tokenizer.json을 읽어 순수 파이썬으로 토큰 id를 만든다.

왜 직접 만드나: HuggingFace `tokenizers`는 이 어휘(25만 개)를 올리는 데만 약 280MB를 쓴다(실측). 무료 배포 서버(512MB)에는 모델(약 130MB)과 함께
올릴 수 없어서, 어휘를 파이썬 dict로만 들고 Viterbi로 자른다(약 40MB). 2026-11-10에 이 저장소의 문서 줄 60,006개를 `tokenizers`와 대조해
토큰 id가 99.88% 같았다(다른 74줄은 OCR 잡음 속 아랍·인도계 결합 부호의 순서 차이 — 한글·영문·숫자·기호는 모두 같음).

처리 순서(tokenizer.json 설정과 같게):
  1) 정규화: NFKC + 제어문자 제거 + 여러 공백을 하나로      (원본은 SentencePiece nmt_nfkc 표 — 한글·영문·숫자·흔한 기호에서는 NFKC와 같다)
  2) 공백에서 나누고 낱말 앞에 '▁'를 붙인다(Metaspace)
  3) 낱말마다 점수 합이 가장 큰 조각 나누기(Viterbi). 어휘에 없는 글자는 <unk>(연달아 나오면 하나로)
  4) <s> … </s> 를 붙이고 max_len에서 자른다
"""
import json
import re
import unicodedata

BOS, PAD, EOS, UNK = 0, 1, 2, 3
_SPACE = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u200e\u200f\ufeff\ufffd\u1680\u2581\t\n\r\x0b\x0c\u00a0\u2028\u2029\u3000"), " ")
_DROP_MN = set(map(chr, [0x300, 0x301, 0x302, 0x303, 0x304, 0x306, 0x307, 0x308, 0x309, 0x30a, 0x30c, 0x30f, 0x311, 0x323, 0x325, 0x328, 0x340, 0x341]))


def export_vocab(tokenizer_json_path, vocab_tsv_path):
    """tokenizer.json(17MB JSON) → vocab.tsv('조각<TAB>점수', 줄 번호 = 토큰 id). 서버는 이 파일만 읽는다 — 큰 JSON을 메모리에 올리지 않으려고."""
    with open(tokenizer_json_path, encoding="utf-8") as f:
        t = json.load(f)
    m = t["model"]
    if m.get("type") != "Unigram":
        raise ValueError("Unigram 토크나이저가 아닙니다: " + str(m.get("type")))
    with open(vocab_tsv_path, "w", encoding="utf-8", newline="\n") as g:
        for piece, score in m["vocab"]:
            if "\t" in piece or "\n" in piece or "\r" in piece:
                piece = ""                  # 줄·탭이 든 조각은 정규화 뒤 본문에 나올 수 없다 → 자리(id)만 지킨다
            g.write(f"{piece}\t{score!r}\n")
    return len(m["vocab"])


class UnigramTokenizer:
    def __init__(self, path):
        """path = vocab.tsv(권장) 또는 tokenizer.json"""
        from array import array
        self.unk_id = UNK
        self.vocab = {}                     # 조각 → id
        self.scores = array("f")            # id → 점수
        self.maxlen = 1
        if path.endswith(".json"):
            with open(path, encoding="utf-8") as f:
                rows = json.load(f)["model"]["vocab"]
            it = ((p, s) for p, s in rows)
        else:
            def gen():
                with open(path, encoding="utf-8", newline="\n") as f:
                    for line in f:
                        p, _, s = line.rstrip("\n").partition("\t")
                        yield p, float(s)
            it = gen()
        lo = 0.0
        for i, (piece, score) in enumerate(it):
            self.scores.append(score)
            if piece and piece not in self.vocab and piece not in ("<s>", "<pad>", "</s>", "<unk>", "<mask>"):
                self.vocab[piece] = i       # 특수 토큰 글자열이 본문에 나와도 특수 토큰으로 읽지 않는다
                if len(piece) > self.maxlen:
                    self.maxlen = len(piece)
            if score < lo:
                lo = score
        self.unk_score = lo - 10.0          # SentencePiece와 같은 규칙: 가장 낮은 점수보다 10 낮게

    @staticmethod
    def normalize(text):
        """SentencePiece nmt_nfkc 정규화와 같게: 폭 없는 공백·대체 문자(U+FFFD)·'▁'는 공백으로, NFKC(단 전각 물결 '～'는 그대로),
        제어문자와 떨어져 남은 결합 부호는 지우고, 여러 공백은 하나로. (기준 구현과 다른 글자 130개를 전수 비교해 맞춘 규칙)"""
        text = (text or "").translate(_SPACE).replace("\uff5e", "\ue000")
        text = unicodedata.normalize("NFKC", text).replace("\ue000", "\uff5e")
        text = "".join(" " if ch in "\t\n\r\u00a0\u3000" else ch for ch in text if not (ch < " " or ch == "\x7f" or ch in _DROP_MN))
        return re.sub(r" {2,}", " ", text).strip()

    def _word(self, w):
        """한 낱말('▁' 포함)을 점수 합이 최대가 되게 나눈다 → id 목록."""
        n = len(w)
        best = [float("-inf")] * (n + 1)
        back = [None] * (n + 1)
        best[0] = 0.0
        vocab, scores, maxlen, unk_score = self.vocab, self.scores, self.maxlen, self.unk_score
        for i in range(n):
            bi = best[i]
            if bi == float("-inf"):
                continue
            hit_single = False
            for j in range(i + 1, min(n, i + maxlen) + 1):
                e = vocab.get(w[i:j])
                if e is not None:
                    s = bi + scores[e]
                    if s > best[j]:
                        best[j] = s
                        back[j] = (i, e)
                    if j == i + 1:
                        hit_single = True
            if not hit_single:              # 이 글자 하나짜리 조각이 없으면 <unk> 한 글자로도 갈 수 있게
                s = bi + unk_score
                if s > best[i + 1]:
                    best[i + 1] = s
                    back[i + 1] = (i, self.unk_id)
        ids, j = [], n
        while j > 0:
            i, tid = back[j]
            ids.append(tid)
            j = i
        ids.reverse()
        out = []
        for tid in ids:                     # 연달은 <unk>는 하나로
            if tid == self.unk_id and out and out[-1] == self.unk_id:
                continue
            out.append(tid)
        return out

    def encode(self, text, max_len=512):
        ids = [BOS]
        for w in self.normalize(text).split(" "):
            if w:
                ids.extend(self._word("▁" + w))
                if len(ids) >= max_len - 1:
                    break
        ids = ids[: max_len - 1]
        ids.append(EOS)
        return ids
