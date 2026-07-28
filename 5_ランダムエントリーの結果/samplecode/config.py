from pathlib import Path

# 保存先のベースディレクトリ。各自の環境に合わせて書き換える。
# Path.home() を使うことで、コードにユーザー名を直書きせずに済む。
project_base = Path.home() / 'path/to/your/project'

# ================================================
# config.py
#   CSV ファイルパス・描画パラメータなどの定数を管理する。
# ================================================

# ランダムエントリー（列名: pattern）
class RANDOM:
    BUCKET      = '../data/bucket_random.csv'
    BOXPLOT     = '../data/boxplot_random.csv'
    col_pattern = 'pattern'

    # プロット画像の保存設定
    #   FIG_DIR に kind(hist/box/violin)×N の組み合わせで PNG を吐き出す。
    #   ファイル名は NAME_TMPL で一元管理し、path() でフルパスを生成する。
    class SAVE:
        FIG_DIR      = project_base / 'article/5_random_entry/image'  # 保存先（無ければ実行時に自動作成）
        DPI          = 150                    # 保存解像度
        DATE_TAG     = 'YYMMDD'               # ファイル名の日付プレフィックス
        start_fignum = 5                      # 図番号の開始値
        # {fignum}=図番号, {N}=ホライズン, {kind}='hist'/'box'/'violin'
        NAME_TMPL    = '図{fignum}_{N}日後の結果_{kind}.png'

        @classmethod
        def path(cls, fignum: int, kind: str, N: int) -> Path:
            """図番号・kind・N からフルパスを組み立てる。"""
            fname = cls.NAME_TMPL.format(fignum=fignum, kind=kind, N=N)
            return cls.FIG_DIR / fname


# 描画共通パラメータ
#   単独表示・比較表示の両方で同じ値を参照させるため、
#   データセット別クラスとは切り離して共通化する。
class PLOT:
    HORIZONS     = (10, 20, 30, 40)
    CLIP_HIST    = (-50, 50)
    BOX_YLIM     = (-15, 25)
    BOX_PREFIXES = ('forward_return', 'max_gain', 'gain_next', 'max_loss', 'loss_next')
    BOX_LABELS   = ('最終損益', '最大利益\n(理想天井)', '天井翌日\n実現損益', '最大損失\n(理想底)', '底翌日\n実現損益')


class COLORS:
    HISTGRAM_RANDOM = '#1a4a7a'
