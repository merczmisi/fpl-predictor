from pprint import pprint

import matplotlib.pyplot as plt

from fpl_draft.api import get_event_fixtures
from fpl_draft.storage import load_league_history_pivot, save_league_history
from fpl_session import FPLSession

league_id = 55729

fpl = FPLSession(profile_dir="~/.fpl-playwright", headless=True)
try:
    # r = fpl.my_team(299995)

    # print(r)

    # selected = r[
    #     [
    #         "web_name",
    #         "form",
    #         "points_per_game",
    #         "base_points",
    #     ]
    # ]
    # print(selected.sort_values(by="base_points", ascending=False))

    # r = fpl.get_expected_points_for_my_team(5)

    #     [
    #     {'player_id': 10, 'traded_with': 499, 'event': 5
    #     },
    #     {'player_id': 556, 'traded_with': 236, 'event': 5
    #     },
    #     {'player_id': travernier_18, 'traded_with': enzo_5, 'event': 3
    #     },
    #     {'player_id': 393, 'traded_with': 389, 'event': 4
    #     }
    # ]

    # selected = r[
    #     [
    #         "id",
    #         "web_name",
    #         "next_match_difficulty",
    #         "points_per_game",
    #         "next_opponent",
    #         "next_match_difficulty",
    #     ]
    # ]
    # print(selected)
    # print("\nTotal expected points (first 11):", selected['expected_points'].head(11).sum())
    # print("\nTotal points (first 11):", selected['event_points'].head(11).sum())

    # print(f"Current event: {r['current_event']}, next event: {r['next_event']}, processing status: {r['processing_status']}")

    # fixtures = get_event_fixtures(fpl, 3)
    # print(f"Received {len(fixtures)} fixtures:")
    # pprint(fixtures)

    # players = fpl.get_players_on_form_by_position("fwd", 20)

    # selected = players[
    #     [
    #         'id',
    #         'web_name',
    #         'form',
    #         'points_per_game',
    #         'base_points',
    #         'team',
    #         # 'element_type',
    #         'base_points'
    #     ]
    # ]
    # print(selected)
    # print("\nTotal expected points (first 11):", selected['expected_points'].head(11).sum())
    # Read back the historical rows as a chart-ready pivot

    # Save one snapshot for this week
    fpl.sync_league_history(league_id)
    pivot = load_league_history_pivot(league_id)

    pivot = pivot.loc[pivot.index >= 7]

    print(pivot)

    ax = pivot.plot(
        kind="line",
        marker="o",
        figsize=(12, 7),
        linewidth=2,
        alpha=0.9,
    )

    ax.invert_yaxis()
    ax.set_title(f"League {league_id} - Position by Gameweek")
    ax.set_xlabel("Gameweek")
    ax.set_ylabel("Position")
    ax.grid(True, linestyle="--", alpha=0.5)
    ax.legend(title=None, bbox_to_anchor=(1.02, 1), loc="upper left")

    plt.tight_layout()
    plt.show()
finally:
    fpl.close()
