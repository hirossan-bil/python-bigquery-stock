# ================================================
# plot_utils.py
#   ヒストグラム・箱ひげ・バイオリンの描画関数。
#   各ノートブックから import して使う共通モジュール。
#   ax を引数で受け取る設計なので、1つの ax に複数データを重ね合わせられる。
#
#   【CSVの前提】
#   bucket CSV  : rate_pattern, bucket_rate, count (+ 任意の絞り込み用列)
#   boxplot CSV : rate_pattern, n_total, n_clipped,
#                 outer_rate, outer_max, outer_min,
#                 whislo, q1, med, q3, whishi, mean_v (+ 任意の絞り込み用列)
#
#   絞り込み用列はデータセットごとに異なる
#     （例: daiyousen版は R, X, great_bullish_flag / GC版は short_ma, long_ma など）。
#   これらは filters: dict[str, object] に {列名: 値} で渡す。
#   ランダムエントリーには絞り込み用列が無いため filters=None で呼ぶ。
# ================================================
from __future__ import annotations

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
from scipy.stats import gaussian_kde


# ================================================
#   データ取得ヘルパー
# ================================================

def get_sub(
    df_bucket: pd.DataFrame,
    rate_pattern: str,
    clip: tuple[float, float],
    filters: dict[str, object] | None = None,
) -> pd.DataFrame:
    """bucket CSV から指定パターンを取得してクリップする。

    filters: 追加の絞り込み条件を {列名: 値} で指定する
             （例: {'R': 5, 'X': 2, 'great_bullish_flag': 1}）。
    """
    mask = df_bucket['rate_pattern'] == rate_pattern
    if filters:
        for col, val in filters.items():
            mask &= df_bucket[col] == val
    sub = df_bucket[mask][['bucket_rate', 'count']].dropna().copy()
    sub = sub[(sub['bucket_rate'] >= clip[0]) & (sub['bucket_rate'] <= clip[1])]
    return sub


def get_box_stats(
    df_box: pd.DataFrame,
    rate_pattern: str,
    filters: dict[str, object] | None = None,
) -> dict:
    """boxplot CSV から ax.bxp 用の5数要約辞書を返す。"""
    mask = df_box['rate_pattern'] == rate_pattern
    if filters:
        for col, val in filters.items():
            mask &= df_box[col] == val
    row = df_box[mask].iloc[0]
    return {
        'whislo': float(row['whislo']),
        'q1'    : float(row['q1']),
        'med'   : float(row['med']),
        'q3'    : float(row['q3']),
        'whishi': float(row['whishi']),
        'mean'  : float(row['mean_v']),
        'fliers': [],
    }


def weighted_stats(sub: pd.DataFrame) -> tuple[float, float, float, float]:
    """集計データから (total, mean, median, win_rate) を返す。"""
    total  = sub['count'].sum()
    mean_v = (sub['bucket_rate'] * sub['count']).sum() / total
    sub_s  = sub.sort_values('bucket_rate')
    cumsum = sub_s['count'].cumsum()
    med_v  = float(sub_s.loc[cumsum >= total / 2, 'bucket_rate'].iloc[0])
    win_r  = sub[sub['bucket_rate'] > 0]['count'].sum() / total * 100
    return total, mean_v, med_v, win_r


# ================================================
#   ① ヒストグラム描画
# ================================================

def plot_hist(
    ax: plt.Axes,
    df_bucket: pd.DataFrame,
    rate_pattern: str,
    clip: tuple[float, float],
    color: str,
    label: str,
    alpha: float = 0.6,
    filters: dict[str, object] | None = None,
    show_stats: bool = True,
) -> None:
    """ヒストグラムを ax に描画する。重ね合わせ時は alpha を下げて使う。

    show_stats=True のとき、系列単独の平均線・統計ボックス（左上）を描画する。
    複数系列を重ね合わせる場合は show_stats=False にして、
    呼び出し側（plot_compare など）でまとめて1つの統計ボックスを描く想定。
    """
    sub = get_sub(df_bucket, rate_pattern, clip, filters)
    if sub.empty:
        return
    total, mean_v, med_v, win_r = weighted_stats(sub)

    ax.bar(sub['bucket_rate'], sub['count'], width=0.9,
           color=color, edgecolor='none', alpha=alpha, label=label)

    if show_stats:
        ax.axvline(mean_v, color=color, lw=1.4, ls='--', alpha=0.9,
                   label=f'{label} 平均: {mean_v:.2f}%')
        ax.text(0.02, 0.95,
                f'{label}  勝率 {win_r:.1f}%  n={total:,}',
                transform=ax.transAxes, ha='left', va='top',
                fontsize=8, color=color,
                bbox=dict(boxstyle='round,pad=0.2', facecolor='white',
                          edgecolor=color, alpha=0.7))

    ax.axvline(0, color='#333333', lw=0.8, zorder=0)
    ax.set_xlabel('損益率 (%)', fontsize=10)
    ax.set_ylabel('件数', fontsize=10)
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f'{int(x):,}'))


# ================================================
#   ② 箱ひげ描画
# ================================================

def plot_box(
    ax: plt.Axes,
    df_box: pd.DataFrame,
    rate_patterns: list[str],
    color: str,
    label: str,
    box_ylim: tuple[float, float],
    positions: list[float],
    width: float = 0.35,
    filters: dict[str, object] | None = None,
    show_q_labels: bool = False,
    q_label_side: str = 'left',     # 'left' or 'right'：Q値テキストを自分の箱のどちら側に寄せるか
    label_row: int = 0,             # 複数系列を比較する際、テキストを縦にずらす段数（0が基準、系列ごとに+1ずつ）
    group_boundaries: list[float] | None = None,  # ラベル間の縦罫線のx座標リスト
) -> None:
    """箱ひげ図を ax に描画する。重ね合わせ時は positions をずらして並べる。

    Q1/Q2/Q3テキストは「自分の箱のすぐ横」に留める設計にしている
    （隣のカテゴリまで押し出すと、複数系列を並べたときに隣接カテゴリの
    テキストと衝突するため）。系列を複数重ねる場合は、label_row を
    系列ごとに 0, 1, 2... とずらして縦方向の衝突を避ける。

    Args:
        ax:                描画先の Axes。
        df_box:            boxplot CSV の DataFrame。
        rate_patterns:     描画する rate_pattern のリスト。
        color:             箱の色。
        label:             凡例ラベル。
        box_ylim:          縦軸の固定範囲 (下限, 上限)。
        positions:         各箱の x 座標リスト。
        width:             箱の幅。
        filters:           絞り込み条件 {列名: 値}。ランダムエントリーは None。
        show_q_labels:     Q1/Q2/Q3 の値をテキストで表示するか。
        q_label_side:      Q値テキストを自分の箱の左('left')か右('right')に寄せるか。
        label_row:         Q値テキストの縦方向の段数（0始まり）。系列を重ねる際、
                            系列ごとに変えて縦の衝突を避ける。
        group_boundaries:  ラベル間に縦罫線を引くx座標のリスト。
    """
    stats_list = [get_box_stats(df_box, rp, filters) for rp in rate_patterns]
    y_lo, y_hi = box_ylim
    hw = width / 2

    bp = ax.bxp(
        stats_list,
        positions    = positions,
        widths       = width,
        patch_artist = True,
        showfliers   = False,
        showmeans    = True,
        meanprops    = dict(marker='D', markerfacecolor=color,
                            markeredgecolor=color, markersize=5, zorder=5),
        medianprops  = dict(color='white', linewidth=1.8),
        whiskerprops = dict(color=color, linewidth=1.2),
        capprops     = dict(color=color, linewidth=1.2),
        boxprops     = dict(linewidth=0),
    )
    for patch in bp['boxes']:
        patch.set_facecolor(color)
        patch.set_alpha(0.75)

    # 凡例用ダミー
    ax.plot([], [], color=color, linewidth=6, alpha=0.75, label=label)

    for i, st in zip(positions, stats_list):
        # はみ出たひげ → 矢印＋テキスト（箱の左側に寄せる・改行あり）
        if st['whishi'] > y_hi:
            ax.annotate('', xy=(i, y_hi), xytext=(i, y_hi - 1.2),
                        arrowprops=dict(arrowstyle='->', color=color, lw=1.2))
            ax.text(i - hw+0.05, y_hi - 0.3,
                    f"max:\n{st['whishi']:.1f}%",
                    ha='right', va='top', fontsize=7, color=color)
        if st['whislo'] < y_lo:
            ax.annotate('', xy=(i, y_lo), xytext=(i, y_lo + 1.2),
                        arrowprops=dict(arrowstyle='->', color=color, lw=1.2))
            ax.text(i - hw+0.05, y_lo + 0.3,
                    f"min:\n{st['whislo']:.1f}%",
                    ha='right', va='bottom', fontsize=7, color=color)

        # Q1/Q2/Q3 を1ブロックにまとめて配置
        # 「隣のカテゴリ方向へ押し出す」のではなく「自分の箱のすぐ横」に留めることで、
        # 隣接カテゴリのテキストとの衝突を避ける。縦方向は label_row でずらす。
        if show_q_labels:
            if q_label_side == 'right':
                x_q = i + 0.05
                ha  = 'left'
            else:
                x_q = i - 0.05
                ha  = 'right'
            block = (
                f"Q3:{st['q3']:+.1f}%\n"
                f"Q2:{st['med']:+.1f}%\n"
                f"Q1:{st['q1']:+.1f}%"
            )
            y_range     = box_ylim[1] - box_ylim[0]
            base_offset = y_range * 0.08
            row_gap     = y_range * 0.12
            offset      = base_offset + label_row * row_gap
            ax.text(x_q, st['q3']+offset, block,
                    ha=ha, va='top', fontsize=6.5, color=color,
                    linespacing=1.3)

    # ラベル間の縦罫線
    if group_boundaries:
        for xb in group_boundaries:
            ax.axvline(xb, color='#cccccc', lw=0.8, ls='-', zorder=0)

    ax.set_ylim(y_lo, y_hi)
    ax.axhline(0, color='#333333', lw=0.8)
    ax.set_ylabel('損益率 (%)', fontsize=10)
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f'{x:.0f}%'))


# ================================================
#   ③ バイオリン描画
# ================================================

def plot_violin(
    ax: plt.Axes,
    df_bucket: pd.DataFrame,
    df_box: pd.DataFrame,
    rate_patterns: list[str],
    clip: tuple[float, float],
    color: str,
    label: str,
    positions: list[float],
    scale: float = 0.35,
    bw_method: float = 0.3,
    filters: dict[str, object] | None = None,
    mean_color: str | None = None,  # 平均マーカーの色。None なら color と同じ
    side: str | None = None,        # None: 通常（左右対称）/ 'left' or 'right': 片側だけ描く（比較用）
) -> None:
    """バイオリンプロットを ax に描画する。

    side=None（既定）の場合は左右対称のバイオリンを描く。単独表示はこちら。
    2系列を比較する場合は、side='left'/'right' を使ったスプリットバイオリン
    （1つの山を左右で分割し、片方に系列A、もう片方に系列Bを描く）を推奨する。
    半透明の重ね塗りだと、片方の系列がもう片方の色にほぼ埋もれて見えなくなる
    ことがあるため、それを避ける設計にしている。

    Args:
        mean_color: 平均マーカーの色。ランダム側など色を独立させたいときに指定。
        side:       'left'なら山の左半分だけ、'right'なら右半分だけを描く。
    """
    _mean_color = mean_color if mean_color is not None else color
    first    = True
    x_range  = np.linspace(clip[0], clip[1], 400)

    for i, rp in zip(positions, rate_patterns):
        sub = get_sub(df_bucket, rp, clip, filters)
        if sub.empty or sub['count'].sum() == 0:
            continue

        kde   = gaussian_kde(
            sub['bucket_rate'].to_numpy(),
            weights   = sub['count'].to_numpy() / sub['count'].sum(),
            bw_method = bw_method,
        )
        kde_y = kde(x_range)
        sc    = scale / kde_y.max()

        if side == 'left':
            ax.fill_betweenx(x_range, i - kde_y * sc, i,
                             color=color, alpha=0.85,
                             label=label if first else '_')
            med_x = [i - scale * 0.4, i]
            mean_x = i - scale * 0.5
        elif side == 'right':
            ax.fill_betweenx(x_range, i, i + kde_y * sc,
                             color=color, alpha=0.85,
                             label=label if first else '_')
            med_x = [i, i + scale * 0.4]
            mean_x = i + scale * 0.5
        else:
            ax.fill_betweenx(x_range, i - kde_y * sc, i + kde_y * sc,
                             color=color, alpha=0.65,
                             label=label if first else '_')
            med_x = [i - scale * 0.4, i + scale * 0.4]
            mean_x = i
        first = False

        # 中央値・平均
        st = get_box_stats(df_box, rp, filters)
        ax.plot(med_x, [st['med'], st['med']], color='white', lw=1.8)
        ax.plot(mean_x, st['mean'], marker='D', color=_mean_color,
                markersize=5, zorder=5)

    if side != 'right':   # 中心線は片側描画時に2回描かれるのを避ける
        ax.axhline(0, color='#333333', lw=0.8)
    ax.set_ylabel('損益率 (%)', fontsize=10)
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f'{x:.0f}%'))


# ================================================
#   フルセット描画（単独表示用）
# ================================================

def plot_full(
    df_bucket: pd.DataFrame,
    df_box: pd.DataFrame,
    box_prefixes: list[str],
    box_labels: list[str],
    N: int,
    title_prefix: str,
    color: str,
    clip_hist: tuple[float, float],
    box_ylim: tuple[float, float],
    filters: dict[str, object] | None = None,
) -> None:
    """ヒストグラム・箱ひげ・バイオリンを1セット描画する（単独表示用）。"""
    n_boxes = len(box_prefixes)
    pos     = list(range(2, n_boxes + 2))

    # ── ① ヒストグラム ──────────────────────────────────────────────────
    fig, ax = plt.subplots(figsize=(9, 4))
    plot_hist(ax, df_bucket, f'forward_return_{N}_pct', clip_hist,
              color=color, label=title_prefix, alpha=0.92,
              filters=filters, show_stats=True)
    ax.set_title(f'{title_prefix}  N={N}日後 損益率分布', fontsize=13, pad=10)
    ax.legend(fontsize=9, framealpha=0.7)
    plt.tight_layout()
    plt.show()

    # ── ② 箱ひげ ────────────────────────────────────────────────────────
    rate_patterns = [f'{p}_{N}_pct' for p in box_prefixes]
    # ラベル間の境界（各グループの中央+0.5）
    boundaries = [p + 0.5 for p in pos[:-1]]
    fig, ax = plt.subplots(figsize=(9, 5))
    fig.subplots_adjust(top=0.88)
    plot_box(ax, df_box, rate_patterns, color=color, label=title_prefix,
             box_ylim=box_ylim, positions=pos, width=0.45,
             filters=filters, show_q_labels=True,
             q_label_side='left', group_boundaries=boundaries)
    ax.set_xticks(pos)
    ax.set_xticklabels(box_labels, fontsize=10)
    ax.set_xlim(0.5, n_boxes + 2.5)
    ax.set_title(f'{title_prefix}  N={N}日  各種損益率の分布', fontsize=13, pad=10)
    ax.legend(fontsize=9, framealpha=0.7)
    plt.tight_layout()
    plt.show()

    # ── ③ バイオリン ────────────────────────────────────────────────────
    fig, ax = plt.subplots(figsize=(9, 5))
    plot_violin(ax, df_bucket, df_box, rate_patterns, clip_hist,
                color=color, label=title_prefix, positions=pos,
                scale=0.35, filters=filters)
    ax.set_xticks(pos)
    ax.set_xticklabels(box_labels, fontsize=10)
    ax.set_xlim(0.5, n_boxes + 2.5)
    ax.set_title(f'{title_prefix}  N={N}日  各種損益率の分布（バイオリン）',
                 fontsize=13, pad=10)
    ax.legend(fontsize=9, framealpha=0.7)
    plt.tight_layout()
    plt.show()


# ================================================
#   比較セット描画の内部ヘルパー（ax を受け取って1パネル分だけ描く）
#
#   plot_compare（4枚バラバラ表示）と plot_compare_dashboard（1枚にまとめた
#   2x2表示）の両方から呼ばれる。パネルの中身のロジックは常にここ1箇所だけに
#   置き、表示形式（バラバラ／1枚にまとめる）はこれらを呼ぶ側で決める。
# ================================================

def _compare_hist_panel(
    ax: plt.Axes,
    series: list[dict],
    N: int,
    clip_hist: tuple[float, float],
    title: str,
    fontsize_title: float = 13,
) -> None:
    """重ね描きヒストグラム1パネル分を ax に描く。統計ボックスは全系列まとめて1つ。"""
    stat_lines = []
    for s in series:
        rp = f'forward_return_{N}_pct'
        plot_hist(ax, s['df_bucket'], rp, clip_hist,
                  color=s['color'], label=s['label'],
                  alpha=s.get('alpha', 0.75),
                  filters=s.get('filters'), show_stats=False)
        sub = get_sub(s['df_bucket'], rp, clip_hist, s.get('filters'))
        if not sub.empty:
            total, mean_v, med_v, win_r = weighted_stats(sub)
            stat_lines.append(f"{s['label']}  勝率 {win_r:.1f}%  n={total:,}")
    if stat_lines:
        ax.text(0.98, 0.95, '\n'.join(stat_lines),
                transform=ax.transAxes, ha='right', va='top', fontsize=8, color='#333',
                bbox=dict(boxstyle='round,pad=0.3', facecolor='white',
                          edgecolor='#ccc', alpha=0.85))
    ax.set_title(title, fontsize=fontsize_title, pad=10)
    ax.legend(fontsize=9, framealpha=0.7)


def _solo_hist_panel(
    ax: plt.Axes,
    s: dict,
    N: int,
    clip_hist: tuple[float, float],
    title: str,
    fontsize_title: float = 13,
) -> None:
    """1系列だけの単体ヒストグラム1パネル分を ax に描く（自分のy軸スケール）。"""
    rp = f'forward_return_{N}_pct'
    plot_hist(ax, s['df_bucket'], rp, clip_hist,
              color=s['color'], label=s['label'], alpha=0.92,
              filters=s.get('filters'), show_stats=True)
    ax.set_title(title, fontsize=fontsize_title, pad=10)
    ax.legend(fontsize=9, framealpha=0.7)


def _compare_box_panel(
    ax: plt.Axes,
    series: list[dict],
    box_prefixes: list[str],
    box_labels: list[str],
    N: int,
    box_ylim: tuple[float, float],
    title: str,
    fontsize_title: float = 13,
    legend_outside: bool = True,
) -> None:
    """比較用の箱ひげ図1パネル分を ax に描く（系列数に応じて positions を横にずらす）。"""
    n_boxes       = len(box_prefixes)
    pos           = list(range(2, n_boxes + 2))
    n_series      = len(series)
    rate_patterns = [f'{p}_{N}_pct' for p in box_prefixes]
    boundaries    = [p + 0.5 for p in pos[:-1]]
    box_width     = 0.8 / n_series
    box_offsets   = [-0.4 + box_width * (i + 0.5) for i in range(n_series)]

    q_label_row = 0   # 実際にラベルを表示する系列だけでカウントする段数
    for i, s in enumerate(series):
        offset_pos = [p + box_offsets[i] for p in pos]
        # show_q_labels は系列ごとに明示指定する（既定は非表示）。
        # 両系列分表示するとテキストが密集しやすいため、見せたい系列だけ
        # series の dict に show_q_labels=True を指定する運用にしている。
        show_q = s.get('show_q_labels', False)
        plot_box(ax, s['df_box'], rate_patterns,
                 color=s['color'], label=s['label'],
                 box_ylim=box_ylim, positions=offset_pos, width=box_width * 0.9,
                 filters=s.get('filters'), show_q_labels=show_q,
                 q_label_side='left' if i == 0 else 'right',
                 label_row=q_label_row,
                 group_boundaries=boundaries if i == 0 else None)
        if show_q:
            q_label_row += 1
    ax.set_xticks(pos)
    ax.set_xticklabels(box_labels, fontsize=10)
    ax.set_xlim(pos[0] - 0.7, pos[-1] + 0.7)
    ax.set_title(title, fontsize=fontsize_title, pad=10)
    if legend_outside:
        ax.legend(fontsize=9, framealpha=0.7, loc="upper left", bbox_to_anchor=(1.01, 1), borderaxespad=0)
    else:
        ax.legend(fontsize=9, framealpha=0.7)


def _compare_violin_panel(
    ax: plt.Axes,
    series: list[dict],
    box_prefixes: list[str],
    box_labels: list[str],
    N: int,
    clip_hist: tuple[float, float],
    title: str,
    fontsize_title: float = 13,
) -> None:
    """比較用のバイオリンプロット1パネル分を ax に描く。ちょうど2系列ならスプリット表示。"""
    n_boxes       = len(box_prefixes)
    pos           = list(range(2, n_boxes + 2))
    n_series      = len(series)
    rate_patterns = [f'{p}_{N}_pct' for p in box_prefixes]

    if n_series == 2:
        sides = ['left', 'right']
        for s, side in zip(series, sides):
            plot_violin(ax, s['df_bucket'], s['df_box'], rate_patterns, clip_hist,
                        color=s['color'], label=s['label'], positions=pos,
                        scale=0.35, filters=s.get('filters'),
                        mean_color=s.get('mean_color'), side=side)
    else:
        for s in series:
            plot_violin(ax, s['df_bucket'], s['df_box'], rate_patterns, clip_hist,
                        color=s['color'], label=s['label'], positions=pos,
                        scale=0.35, filters=s.get('filters'),
                        mean_color=s.get('mean_color'))
    ax.set_xticks(pos)
    ax.set_xticklabels(box_labels, fontsize=10)
    ax.set_xlim(pos[0] - 0.7, pos[-1] + 0.7)
    ax.set_title(title, fontsize=fontsize_title, pad=10)
    ax.legend(fontsize=9, framealpha=0.7)


# ================================================
#   比較セット描画（複数系列の重ね合わせ表示用・4枚バラバラ）
# ================================================

def plot_compare(
    series: list[dict],
    box_prefixes: list[str],
    box_labels: list[str],
    N: int,
    title_prefix: str,
    clip_hist: tuple[float, float],
    box_ylim: tuple[float, float],
) -> dict[str, plt.Figure]:
    """複数系列（例：ランダム・大陽線）を重ね合わせたヒストグラム・箱ひげ・
    バイオリンを1セット、それぞれ別の図として描画する（比較表示用）。

    中身の描画ロジックは _compare_hist_panel / _solo_hist_panel /
    _compare_box_panel / _compare_violin_panel にまとめてあり、1枚にまとめた
    ダッシュボード表示をしたい場合は plot_compare_dashboard を使う。

    Args:
        series: 各系列の設定を持つ dict のリスト。各 dict のキーは:
            df_bucket      : bucket CSV を読み込んだ DataFrame（必須）
            df_box         : boxplot CSV を読み込んだ DataFrame（必須）
            label          : 凡例ラベル（必須）
            color          : 系列の色（必須）
            filters        : get_sub/get_box_stats に渡す絞り込み条件の dict（省略可、既定 None）
            alpha          : ヒストグラムの棒の透明度（省略可、既定 0.75）
            mean_color     : バイオリンの平均マーカー色（省略可、既定は color と同じ）
            show_q_labels  : 箱ひげ図でQ1/Q2/Q3のテキストを表示するか（省略可、既定False）。
                             両系列分表示するとテキストが密集しやすいため、見せたい系列だけ指定する。
            solo_hist      : 重ね描きとは別に、その系列だけの単体ヒストグラム（自分のy軸スケール）も
                             作成するか（省略可、既定False）。系列間でnの桁が大きく異なる場合、
                             重ね描きの共通y軸だと少数側の分布形状が潰れて見えなくなるため用意している。
        box_prefixes, box_labels, N, title_prefix, clip_hist, box_ylim:
            plot_full と同様。

    Returns:
        {'hist': Figure, 'box': Figure, 'violin': Figure,
         'hist_solo': [(label, Figure), ...]}   # solo_hist=True の系列がなければ空リスト
    """
    figs: dict[str, plt.Figure] = {}

    # ── ① ヒストグラム（重ね描き） ──────────────────────────────────
    fig, ax = plt.subplots(figsize=(9, 4))
    _compare_hist_panel(ax, series, N, clip_hist, f'{title_prefix}  N={N}日後 損益率分布')
    plt.tight_layout()
    figs['hist'] = fig
    plt.show()

    # ── ①' 単体ヒストグラム（solo_hist=True の系列のみ） ──────────────
    figs['hist_solo'] = []
    for s in series:
        if not s.get('solo_hist', False):
            continue
        fig_solo, ax_solo = plt.subplots(figsize=(9, 4))
        _solo_hist_panel(ax_solo, s, N, clip_hist, f"{s['label']}  N={N}日後 損益率分布")
        plt.tight_layout()
        figs['hist_solo'].append((s['label'], fig_solo))
        plt.show()

    # ── ② 箱ひげ ────────────────────────────────────────────────────
    fig, ax = plt.subplots(figsize=(10, 5.5))
    fig.subplots_adjust(top=0.88)
    _compare_box_panel(ax, series, box_prefixes, box_labels, N, box_ylim,
                        f'{title_prefix}  N={N}日  各種損益率の分布')
    plt.tight_layout()
    figs['box'] = fig
    plt.show()

    # ── ③ バイオリン ────────────────────────────────────────────────
    fig, ax = plt.subplots(figsize=(9, 5))
    _compare_violin_panel(ax, series, box_prefixes, box_labels, N, clip_hist,
                           f'{title_prefix}  N={N}日  各種損益率の分布（バイオリン）')
    plt.tight_layout()
    figs['violin'] = fig
    plt.show()

    return figs


# ================================================
#   比較セット描画（複数系列の重ね合わせ表示用・2x2ダッシュボード1枚）
# ================================================

def plot_compare_dashboard(
    series: list[dict],
    box_prefixes: list[str],
    box_labels: list[str],
    N: int,
    title_prefix: str,
    clip_hist: tuple[float, float],
    box_ylim: tuple[float, float],
    solo_series_index: int | None = None,
) -> plt.Figure:
    """比較チャート4種を、2x2の1枚の図にまとめて描画する。

    左上: 重ね描きヒストグラム（全系列）
    右上: 単体ヒストグラム（solo_series_index で指定した系列。省略時は
          series の中で solo_hist=True の最初の系列、無ければ最後の系列を使う）
    左下: 箱ひげ図
    右下: バイオリンプロット

    plot_compare（4枚バラバラ表示）と描画ロジックを完全に共有しているため、
    見た目はどちらで作っても揃う。plot_compare を呼ばずに、この関数単体で
    プロット・保存できる（呼び出し元のセルを他と独立させられる）。

    Args:
        series, box_prefixes, box_labels, N, title_prefix, clip_hist, box_ylim:
            plot_compare と同様。
        solo_series_index: 右上パネルに使う系列のインデックス（省略可）。

    Returns:
        1枚の Figure。
    """
    if solo_series_index is None:
        solo_series_index = next(
            (i for i, s in enumerate(series) if s.get('solo_hist', False)),
            len(series) - 1,
        )
    solo_series = series[solo_series_index]

    fig, axes = plt.subplots(2, 2, figsize=(16, 11))
    fig.suptitle(f'{title_prefix}  N={N}日', fontsize=16, y=0.99)

    _compare_hist_panel(axes[0, 0], series, N, clip_hist,
                         '損益率分布（重ね描き）', fontsize_title=12)
    _solo_hist_panel(axes[0, 1], solo_series, N, clip_hist,
                      f"{solo_series['label']}  単体分布", fontsize_title=12)
    _compare_box_panel(axes[1, 0], series, box_prefixes, box_labels, N, box_ylim,
                        '各種損益率の分布（箱ひげ）', fontsize_title=12, legend_outside=False)
    _compare_violin_panel(axes[1, 1], series, box_prefixes, box_labels, N, clip_hist,
                           '各種損益率の分布（バイオリン）', fontsize_title=12)

    plt.tight_layout(rect=[0, 0, 1, 0.97])
    return fig