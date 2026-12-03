"""Critical path (CPM), PERT and Monte Carlo analysis for the project plan.

Usage:  python docs/schedule/schedule.py   (needs numpy; graphviz 'dot' for the diagram)
Reads activities.csv and milestones.csv, writes results.json and network.* files.
Durations are in working days (Mon-Fri). Day 1 is Monday October 5, 2026.
"""
import csv
import datetime as dt
import json
import math
import pathlib
import subprocess

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
START = dt.date(2026, 10, 5)
DEADLINE_DAYS = 60          # 12 weeks x 5 working days (Oct 5 to Dec 25)
RATE = 30                   # CAD per hour
LOE = [                     # level-of-effort work, not part of the network
    ('PM', 'Project management, status meetings and change control', 'Lina', 20),
    ('QA', 'Quality assurance, test reporting and schedule updates', 'Abbaba', 12),
]
RUNS = 10000
SEED = 4105


def load():
    """Read the activity list and return it in topological order."""
    with open(HERE / 'activities.csv', newline='', encoding='utf-8') as fh:
        rows = list(csv.DictReader(fh))
    acts = {}
    for row in rows:
        acts[row['id']] = {
            'id': row['id'], 'name': row['name'], 'owner': row['owner'],
            'o': float(row['optimistic']), 'm': float(row['most_likely']),
            'p': float(row['pessimistic']), 'hours': int(row['effort_hours']),
            'pred': [p for p in row['predecessors'].split(';') if p],
        }
    order, seen = [], set()

    def visit(key):
        if key in seen:
            return
        for pred in acts[key]['pred']:
            visit(pred)
        seen.add(key)
        order.append(key)

    for key in acts:
        visit(key)
    return acts, order


def workday(n):
    """Calendar date of working day n (1 = Oct 5, 2026)."""
    day, count = START, 0
    while True:
        if day.weekday() < 5:
            count += 1
            if count == n:
                return day
        day += dt.timedelta(days=1)


def cpm(acts, order):
    """Forward and backward pass with most likely durations."""
    for key in order:
        a = acts[key]
        a['es'] = max((acts[p]['ef'] for p in a['pred']), default=0)
        a['ef'] = a['es'] + a['m']
    end = max(a['ef'] for a in acts.values())
    succ = {k: [] for k in acts}
    for key, a in acts.items():
        for p in a['pred']:
            succ[p].append(key)
    for key in reversed(order):
        a = acts[key]
        a['lf'] = min((acts[s]['ls'] for s in succ[key]), default=end)
        a['ls'] = a['lf'] - a['m']
        a['slack'] = a['ls'] - a['es']
    return end, succ


def critical_path(acts, order):
    """One critical path from the first to the last critical activity."""
    crit = [k for k in order if abs(acts[k]['slack']) < 1e-9]
    return crit


def pert_path(acts, order):
    """Longest path by expected (PERT) duration: the path used for the analytic PERT."""
    best, prev = {}, {}
    for key in order:
        te = (acts[key]['o'] + 4 * acts[key]['m'] + acts[key]['p']) / 6
        base, arg = 0.0, None
        for pred in acts[key]['pred']:
            if best[pred] > base:
                base, arg = best[pred], pred
        best[key], prev[key] = base + te, arg
    node = max(best, key=best.get)
    path = []
    while node:
        path.append(node)
        node = prev[node]
    return path[::-1]


def pert_stats(a):
    """Expected duration and variance of one activity."""
    return (a['o'] + 4 * a['m'] + a['p']) / 6, ((a['p'] - a['o']) / 6) ** 2


def monte_carlo(acts, order, kind):
    """Sample all durations, run the network, return finish times and per-run data."""
    rng = np.random.default_rng(SEED)
    n = RUNS
    dur = {}
    for key in order:
        a = acts[key]
        if a['p'] == a['o']:
            dur[key] = np.full(n, a['m'])
        elif kind == 'pert':
            alpha = 1 + 4 * (a['m'] - a['o']) / (a['p'] - a['o'])
            beta = 1 + 4 * (a['p'] - a['m']) / (a['p'] - a['o'])
            dur[key] = a['o'] + rng.beta(alpha, beta, n) * (a['p'] - a['o'])
        else:
            dur[key] = rng.triangular(a['o'], a['m'], a['p'], n)
    ef = {}
    for key in order:
        start = np.zeros(n)
        for pred in acts[key]['pred']:
            start = np.maximum(start, ef[pred])
        ef[key] = start + dur[key]
    finish = np.max([ef[k] for k in order], axis=0)
    # criticality: backward pass per run
    succ = {k: [] for k in acts}
    for key, a in acts.items():
        for pred in a['pred']:
            succ[pred].append(key)
    lf = {}
    for key in reversed(order):
        late = np.full(n, 1e9)
        for s in succ[key]:
            late = np.minimum(late, lf[s] - dur[s])
        lf[key] = np.where(late > 1e8, finish, late)
    crit = {k: float(np.mean(np.abs(lf[k] - ef[k]) < 1e-6)) for k in order}
    return finish, ef, dur, crit


def pct(arr, q):
    """Percentile helper returning a float."""
    return float(np.percentile(arr, q))


def main():  # pylint: disable=too-many-locals
    """Run all analyses and write results.json plus the diagram."""
    acts, order = load()
    end, _ = cpm(acts, order)
    crit = critical_path(acts, order)
    effort = sum(a['hours'] for a in acts.values()) + sum(x[3] for x in LOE)
    # PERT on the critical path
    path = pert_path(acts, order)
    exp_sum = sum(pert_stats(acts[k])[0] for k in path)
    var_sum = sum(pert_stats(acts[k])[1] for k in path)
    sigma = math.sqrt(var_sum)

    def phi(z):
        return 0.5 * (1 + math.erf(z / math.sqrt(2)))

    res = {
        'activities': len([a for a in acts.values() if a['m'] > 0]),
        'milestones': len([a for a in acts.values() if a['m'] == 0]),
        'planned_duration_days': end,
        'planned_finish': workday(int(end)).isoformat(),
        'deadline_days': DEADLINE_DAYS,
        'float_to_deadline_days': DEADLINE_DAYS - end,
        'effort_hours_total': effort,
        'labour_cost_cad': effort * RATE,
        'critical_activities': crit,
        'pert_path': path,
        'pert': {
            'expected_days': exp_sum, 'sigma_days': sigma,
            'p_finish_within_deadline': phi((DEADLINE_DAYS - exp_sum) / sigma),
            'p_finish_within_planned': phi((end - exp_sum) / sigma),
        },
        'owner_hours': {},
    }
    for a in acts.values():
        res['owner_hours'][a['owner']] = res['owner_hours'].get(a['owner'], 0) + a['hours']
    for _, _, owner, hours in LOE:
        res['owner_hours'][owner] += hours
    res['owner_hours'].pop('-', None)
    # Monte Carlo (two distributions)
    for kind in ('pert', 'triangular'):
        finish, ef, dur, critidx = monte_carlo(acts, order, kind)
        hours_factor = np.zeros(RUNS)
        for key in order:
            if acts[key]['m'] > 0:
                hours_factor += acts[key]['hours'] * dur[key] / acts[key]['m']
        loe_hours = sum(x[3] for x in LOE)
        labour = (hours_factor + loe_hours * finish / end) * RATE
        res[f'mc_{kind}'] = {
            'runs': RUNS, 'seed': SEED,
            'mean': float(np.mean(finish)), 'std': float(np.std(finish)),
            'p10': pct(finish, 10), 'p50': pct(finish, 50), 'p80': pct(finish, 80),
            'p90': pct(finish, 90), 'p95': pct(finish, 95), 'max': float(finish.max()),
            'p_within_planned': float(np.mean(finish <= end + 1e-9)),
            'p_within_deadline': float(np.mean(finish <= DEADLINE_DAYS + 1e-9)),
            'labour_mean': float(np.mean(labour)), 'labour_p50': pct(labour, 50),
            'labour_p80': pct(labour, 80), 'labour_p90': pct(labour, 90),
            'p_labour_within_12000': float(np.mean(labour <= 12000)),
            'p_labour_within_13500': float(np.mean(labour <= 13500)),
            'p_labour_within_14000': float(np.mean(labour <= 14000)),
            'milestones': {
                k: {'planned_day': acts[k]['ef'],
                    'p_on_time': float(np.mean(ef[k] <= acts[k]['ef'] + 1e-9)),
                    'p80_day': pct(ef[k], 80)}
                for k in acts if k.startswith('M')},
            'criticality': {k: round(v, 3) for k, v in critidx.items() if acts[k]['m'] > 0},
            'hist': np.histogram(finish, bins=np.arange(50, 80, 1))[0].tolist(),
        }
        if kind == 'pert':
            np.save(HERE / 'finish_pert.npy', finish)
    res['table'] = [
        {'id': k, 'name': acts[k]['name'], 'owner': acts[k]['owner'],
         'pred': acts[k]['pred'], 'o': acts[k]['o'], 'm': acts[k]['m'], 'p': acts[k]['p'],
         'te': round(pert_stats(acts[k])[0], 2), 'var': round(pert_stats(acts[k])[1], 3),
         'es': acts[k]['es'], 'ef': acts[k]['ef'], 'ls': acts[k]['ls'], 'lf': acts[k]['lf'],
         'slack': acts[k]['slack'], 'hours': acts[k]['hours'],
         'start_date': workday(int(acts[k]['es']) + 1).isoformat() if acts[k]['m'] else '',
         'finish_date': workday(int(acts[k]['ef'])).isoformat()}
        for k in order]
    (HERE / 'results.json').write_text(json.dumps(res, indent=1), encoding='utf-8')
    return acts, order, res


GROUPS = {
    'network_1': ['A1', 'A2', 'A3', 'M1', 'B1', 'B2', 'B3', 'B4', 'B5', 'M2'],
    'network_2': ['C1', 'C2', 'C3', 'C4', 'C5', 'D1', 'D2', 'D3', 'D4', 'E1', 'E2', 'E3',
                  'F1', 'M3'],
    'network_3': ['G1', 'G2', 'G3', 'G4', 'G5', 'G6', 'M4', 'H1', 'H2', 'H3', 'M5', 'I0',
                  'I1', 'J1', 'K1', 'M6'],
}


def wrap(text, width=24):
    """Wrap an activity name for the node label."""
    line, wrapped = '', []
    for word in text.split():
        if len(line) + len(word) > width and line:
            wrapped.append(line)
            line = word
        else:
            line = (line + ' ' + word).strip()
    wrapped.append(line)
    return '<BR/>'.join(wrapped)


def node_line(acts, key, crit):
    """Graphviz node statement for one activity or milestone."""
    a = acts[key]
    hot = key in crit
    border = '#c0392b' if hot else '#555555'
    fill = '#fdecea' if hot else '#ffffff'
    if a['m'] == 0:
        return (f' {key} [shape=box, style="rounded,filled", fillcolor="#e8f0fe", '
                f'color="{border}", fontname="Helvetica-Bold", '
                f'label="{key} {a["name"]}\\nday {int(a["ef"])}"];')
    label = (
        f'<<TABLE BORDER="2" COLOR="{border}" CELLBORDER="1" CELLSPACING="0" '
        f'CELLPADDING="3" BGCOLOR="{fill}">'
        f'<TR><TD>{int(a["es"])}</TD><TD><B>{key}</B></TD><TD>{int(a["ef"])}</TD></TR>'
        f'<TR><TD COLSPAN="3">{wrap(a["name"])}<BR/>({int(a["m"])} d, {a["owner"]})</TD></TR>'
        f'<TR><TD>{int(a["ls"])}</TD><TD>slack {int(a["slack"])}</TD>'
        f'<TD>{int(a["lf"])}</TD></TR></TABLE>>')
    return f' {key} [label={label}];'


def write_dot(acts, order, res):
    """Write the activity-on-node diagrams (three parts) and render them."""
    crit = set(res['critical_activities'])
    for name, members in GROUPS.items():
        lines = ['digraph G {', ' rankdir=TB; nodesep=0.25; ranksep=0.45;',
                 ' node [shape=plaintext, fontname="Helvetica", fontsize=11];',
                 ' edge [color="#555555", arrowsize=0.7];']
        stubs = set()
        for key in order:
            if key not in members:
                continue
            lines.append(node_line(acts, key, crit))
            for pred in acts[key]['pred']:
                if pred not in members:
                    stubs.add(pred)
        for pred in sorted(stubs):
            lines.append(f' ext_{pred} [shape=box, style="dashed", fontsize=10, '
                         f'label="from {pred}\\n(end day {int(acts[pred]["ef"])})"];')
        for key in order:
            if key not in members:
                continue
            for pred in acts[key]['pred']:
                src = pred if pred in members else f'ext_{pred}'
                hot = (key in crit and pred in crit
                       and abs(acts[pred]['ef'] - acts[key]['es']) < 1e-9)
                style = 'color="#c0392b", penwidth=2' if hot else ''
                lines.append(f' {src} -> {key} [{style}];')
        lines.append('}')
        (HERE / f'{name}.dot').write_text('\n'.join(lines), encoding='utf-8')
        subprocess.run(['dot', '-Tpng', '-Gdpi=220', str(HERE / f'{name}.dot'),
                        '-o', str(HERE / f'{name}.png')], check=True)


if __name__ == '__main__':
    A, O, R = main()
    write_dot(A, O, R)
    print(json.dumps({k: v for k, v in R.items() if k not in ('table', 'mc_pert', 'mc_triangular')}, indent=1))
