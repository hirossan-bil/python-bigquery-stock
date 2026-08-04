from pathlib import Path

# ================================================
# config.py
#   CSV ファイルパス・描画パラメータなどの定数を管理する。
#   ※ 公開用にダミー化しています。実際のローカル絶対パスやプロジェクト構成に
#     合わせて project_base・各 CSV パス・SAVE.FIG_DIR を書き換えてください。
# ================================================
project_base = Path.home() / 'path/to/your/project'


# ランダムエントリー（列名: pattern）
class RANDOM:
    BUCKET      = '../data/bucket_random.csv'
    BOXPLOT     = '../data/boxplot_random.csv'
    col_pattern = 'pattern'

    # プロット画像の保存設定（記事5：単独表示分）
    class SAVE:
        FIG_DIR      = project_base / 'article/5_random/image'
        DPI          = 150
        DATE_TAG     = 'YYMMDD'
        start_fignum = 6
        NAME_TMPL    = '図{fignum}_{N}日後の結果_{kind}.png'

        @classmethod
        def path(cls, fignum: int, kind: str, N: int) -> Path:
            fname = cls.NAME_TMPL.format(fignum=fignum, kind=kind, N=N)
            return cls.FIG_DIR / fname


# 大陽線（great_bullish_flags 由来。列名: rate_pattern, R, X, great_bullish_flag）
class GREATBULLISH:
    BUCKET      = '../data/bucket_greatbullish.csv'
    BOXPLOT     = '../data/boxplot_greatbullish.csv'
    col_pattern = 'rate_pattern'
    col_flag    = 'great_bullish_flag'

    # 比較チャートで使う (R, X) の組み合わせ。ここを書き換えるだけで
    # 別バージョン（例: R=10, X=3）の比較チャートに切り替えられる。
    COMPARE_FILTERS = {'R': 30, 'X': 5, 'great_bullish_flag': 1}
    RR = COMPARE_FILTERS['R']
    XX = COMPARE_FILTERS['X']
    LABEL           = f'大陽線({RR}% - {XX}倍)'   # 凡例・タイトルに使うラベル。COMPARE_FILTERS の R と合わせて書き換える

    # プロット画像の保存設定（記事6：ランダムとの比較表示分）
    #   記事5の RANDOM.SAVE とはフォルダ・図番号を分けて管理する。
    class SAVE:
        FIG_DIR      = project_base / 'article/6_greatbullish/image'
        DPI          = 150
        DATE_TAG     = 'YYMMDD'
        start_fignum = 94
        NAME_TMPL    = '図{fignum}_{R}%_{X}倍_{N}日後の結果.png'

        @classmethod
        def path(cls, fignum: int, N: int) -> Path:
            fname = cls.NAME_TMPL.format(fignum=fignum, R=GREATBULLISH.RR, X=GREATBULLISH.XX, N=N)
            return cls.FIG_DIR / fname


# SMAゴールデンクロス（列名: goldencross_flag, rate_pattern）
class GCSMA:
    BUCKET      = '../data/bucket_goldencross_sma.csv'
    BOXPLOT     = '../data/boxplot_goldencross_sma.csv'
    col_pattern = 'rate_pattern'
    col_flag    = 'goldencross_flag'

# EMAゴールデンクロス（列名: goldencross_flag, rate_pattern）
class GCEMA:
    BUCKET      = '../data/bucket_goldencross_ema.csv'
    BOXPLOT     = '../data/boxplot_goldencross_ema.csv'
    col_pattern = 'rate_pattern'
    col_flag    = 'goldencross_flag'

class MACDSW:
    BUCKET      = '../data/bucket_greatcirculationMACD.csv'
    BOXPLOT     = '../data/boxplot_greatcirculationMACD.csv'
    col_pattern = 'rate_pattern'
    col_flag    = 'switching_flag'


# 描画共通パラメータ
#   単独表示（例：ランダムエントリーのみ）と、
#   比較表示（例：ランダムエントリー vs 大陽線）の両方で
#   同じ値を参照させるため、データセット別クラスとは切り離して共通化する。
class PLOT:
    HORIZONS     = (10, 20, 30, 40)
    CLIP_HIST    = (-50, 50)
    BOX_YLIM     = (-15, 25)
    BOX_PREFIXES = ('forward_return', 'max_gain', 'gain_next', 'max_loss', 'loss_next')
    BOX_LABELS   = ('最終損益', '最大利益\n(理想天井)', '天井翌日\n実現損益', '最大損失\n(理想底)', '底翌日\n実現損益')


class COLORS:
    HISTGRAM_RANDOM = '#1a4a7a'
    GREATBULLISH    = '#e07b39'
