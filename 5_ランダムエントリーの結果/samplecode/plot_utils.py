# ================================================
# plot_utils.py
#   ヒストグラム・箱ひげ・バイオリンの描画関数。
#   各ノートブックから import して使う共通モジュール。
#   ax を引数で受け取る設計なので、1つの ax に複数データを重ね合わせられる。
#
#   【CSVの前提】
#   bucket CSV  : flag_col, rate_pattern, bucket_rate, count
#   boxplot CSV : flag_col, rate_pattern, n_total, n_clipped,
#                 outer_rate, outer_max, outer_min,
#                 whislo, q1, med, q3, whishi, mean_v
#
#   flag_col はデータセットごとに異なる（例: 'daiyousen_flag', 'goldencross_flag'）。
#   ランダムエントリーはフラグ列が無いため flag=None, flag_col=None で呼ぶ。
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
    flag: str | None = None,
    flag_col: str | None = None,
) -> pd.DataFrame:
    """bucket CSV から指定パターンを取得してクリップする。"""
    mask = df_bucket['rate_pattern'] == rate_pattern
    if flag is not None and flag_col is not None:
        mask &= df_bucket[flag_col] == flag
    sub = df_bucket[mask][['bucket_rate', 'count']].dropna().copy()
    sub = sub[(sub['bucket_rate'] >= clip[0]) & (sub['bucket_rate'] <= clip[1])]
    return sub


def get_box_stats(
    df_box: pd.DataFrame,
    rate_pattern: str,
    flag: str | None = None,
    flag_col: str | None = None,
) -> dict:
    """boxplot CSV から ax.bxp 用の5数要約辞書を返す。"""
    mask = df_box['rate_pattern'] == rate_pattern
    if flag is not None and flag_col is not None:
        mask &= df_box[flag_col] == flag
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
    flag: str | None = None,
    flag_col: str | None = None,
    show_stats: bool = True,
) -> None:
    """ヒストグラムを ax に描画する。重ね合わせ時は alpha を下げて使う。"""
    sub = get_sub(df_bucket, rate_pattern, clip, flag, flag_col)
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
    flag: str | None = None,
    flag_col: str | None = None,
    show_q_labels: bool = False,
    q_label_side: str = 'left',     # 'left' or 'right'：Q値テキストを箱のどちら側に出すか
    group_boundaries: list[float] | None = None,  # ラベル間の縦罫線のx座標リスト
) -> None:
    """箱ひげ図を ax に描画する。重ね合わせ時は positions をずらして並べる。

    Args:
        ax:                描画先の Axes。
        df_box:            boxplot CSV の DataFrame。
        rate_patterns:     描画する rate_pattern のリスト。
        color:             箱の色。
        label:             凡例ラベル。
        box_ylim:          縦軸の固定範囲 (下限, 上限)。
        positions:         各箱の x 座標リスト。
        width:             箱の幅。
        flag:              フラグ値。ランダムエントリーは None。
        flag_col:          フラグ列名。ランダムエントリーは None。
        show_q_labels:     Q1/Q2/Q3 の値をテキストで表示するか。
        q_label_side:      Q値テキストを箱の左('left')か右('right')に出すか。
        group_boundaries:  ラベル間に縦罫線を引くx座標のリスト。
    """
    stats_list = [get_box_stats(df_box, rp, flag, flag_col) for rp in rate_patterns]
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

        # Q1/Q2/Q3 を1ブロックにまとめてQ3の左上に配置
        if show_q_labels:
            if q_label_side == 'right':
                x_q = i + hw -0.09
                ha  = 'left'
            else:
                x_q = i - hw +0.09
                ha  = 'right'
            block = (
                f"Q3:{st['q3']:+.1f}%\n"
                f"Q2:{st['med']:+.1f}%\n"
                f"Q1:{st['q1']:+.1f}%"
            )
            y_range = box_ylim[1] - box_ylim[0]
            offset  = y_range * 0.1
            ax.text(x_q, st['q3']+offset, block,
                    ha=ha, va='top', fontsize=7, color=color,
                    linespacing=1.4)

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
    flag: str | None = None,
    flag_col: str | None = None,
    mean_color: str | None = None,  # 平均マーカーの色。None なら color と同じ
) -> None:
    """バイオリンプロットを ax に描画する。重ね合わせは同じ positions を渡す。

    Args:
        mean_color: 平均マーカーの色。ランダム側など色を独立させたいときに指定。
    """
    _mean_color = mean_color if mean_color is not None else color
    first    = True
    x_range  = np.linspace(clip[0], clip[1], 400)

    for i, rp in zip(positions, rate_patterns):
        sub = get_sub(df_bucket, rp, clip, flag, flag_col)
        if sub.empty or sub['count'].sum() == 0:
            continue

        kde   = gaussian_kde(
            sub['bucket_rate'].to_numpy(),
            weights   = sub['count'].to_numpy() / sub['count'].sum(),
            bw_method = bw_method,
        )
        kde_y = kde(x_range)
        sc    = scale / kde_y.max()
        ax.fill_betweenx(x_range, i - kde_y * sc, i + kde_y * sc,
                         color=color, alpha=0.65,
                         label=label if first else '_')
        first = False

        # 中央値・平均
        st = get_box_stats(df_box, rp, flag, flag_col)
        ax.plot([i - scale * 0.4, i + scale * 0.4],
                [st['med'], st['med']], color='white', lw=1.8)
        ax.plot(i, st['mean'], marker='D', color=_mean_color,
                markersize=5, zorder=5)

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
    flag: str | None = None,
    flag_col: str | None = None,
) -> None:
    """ヒストグラム・箱ひげ・バイオリンを1セット描画する（単独表示用）。"""
    n_boxes = len(box_prefixes)
    pos     = list(range(2, n_boxes + 2))

    # ── ① ヒストグラム ──────────────────────────────────────────────────
    fig, ax = plt.subplots(figsize=(9, 4))
    plot_hist(ax, df_bucket, f'forward_return_{N}_pct', clip_hist,
              color=color, label=title_prefix, alpha=0.92,
              flag=flag, flag_col=flag_col, show_stats=True)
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
             flag=flag, flag_col=flag_col, show_q_labels=True,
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
                scale=0.35, flag=flag, flag_col=flag_col)
    ax.set_xticks(pos)
    ax.set_xticklabels(box_labels, fontsize=10)
    ax.set_xlim(0.5, n_boxes + 2.5)
    ax.set_title(f'{title_prefix}  N={N}日  各種損益率の分布（バイオリン）',
                 fontsize=13, pad=10)
    ax.legend(fontsize=9, framealpha=0.7)
    plt.tight_layout()
    plt.show()