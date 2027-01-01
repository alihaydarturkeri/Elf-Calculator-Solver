import ast
import csv
import itertools
import json
import math


def verify_program(
    starting_values, targets, program, v_max=10**18, max_regs=48
):
  regs = [None] * max_regs
  for i, val in enumerate(starting_values):
    regs[i] = val

  target_set = set(targets)
  found_targets = set(val for val in starting_values if val in target_set)

  for step_idx, cmd in enumerate(program):
    if len(cmd) != 4:
      return False, f"Adım {step_idx}: Komut 4 elemanlı değil", len(program)
    op, src1, src2, dst = cmd
    if not (
        0 <= src1 < max_regs and 0 <= src2 < max_regs and 0 <= dst < max_regs
    ):
      return False, f"Adım {step_idx}: Geçersiz adres", len(program)
    a, b = regs[src1], regs[src2]
    if a is None or b is None:
      return False, f"Adım {step_idx}: Boş kutu", len(program)

    if op == "+":
      res = a + b
    elif op == "-":
      if a <= b:
        return (
            False,
            f"Adım {step_idx}: Pozitif ihlali ({a}-{b})",
            len(program),
        )
      res = a - b
    elif op == "*":
      res = a * b
    elif op == "/":
      if b == 0 or a % b != 0:
        return (
            False,
            f"Adım {step_idx}: Tam bölünme ihlali ({a}/{b})",
            len(program),
        )
      res = a // b
    else:
      return False, f"Adım {step_idx}: Bilinmeyen işlem", len(program)

    if not (1 <= res <= v_max):
      return False, f"Adım {step_idx}: Sınır dışı ({res})", len(program)

    regs[dst] = res
    if res in target_set:
      found_targets.add(res)

  missing = target_set - found_targets
  if missing:
    return False, f"Eksik hedefler: {len(missing)}", len(program)
  return True, "Başarılı", len(program)


SMALL_PRIMES = [
    2,
    3,
    5,
    7,
    11,
    13,
    17,
    19,
    23,
    29,
    31,
    37,
    41,
    43,
    47,
    53,
    59,
    61,
    67,
    71,
    73,
    79,
    83,
    89,
    97,
]


def solve_puzzle_v21(starting_values, targets, v_max=10**18):
  program = []
  regs = [None] * 48
  n = len(starting_values)
  for i, val in enumerate(starting_values):
    regs[i] = val

  target_set = set(targets)
  found_targets = set(val for val in starting_values if val in target_set)
  max_target = max(targets) if targets else 0

  protected = set(range(n))
  euclid_useful = set()
  last_used = [0] * 48
  step_clock = [0]
  hub_values = set()

  def touch(idx):
    if 0 <= idx < 48:
      step_clock[0] += 1
      last_used[idx] = step_clock[0]

  def alloc_reg(avoid_regs=(), preserve_important=True):
    for idx in range(48):
      if idx not in protected and idx not in avoid_regs and regs[idx] is None:
        return idx

    if preserve_important:
      candidates = [
          idx
          for idx in range(48)
          if idx not in protected
          and idx not in avoid_regs
          and regs[idx] not in euclid_useful
          and regs[idx] not in hub_values
      ]
      if candidates:
        return min(candidates, key=lambda idx: last_used[idx])

    fallback = [
        idx for idx in range(48) if idx not in protected and idx not in avoid_regs
    ]
    if fallback:
      return min(fallback, key=lambda idx: last_used[idx])
    return 47

  def emit(op, s1, s2, d):
    program.append([op, s1, s2, d])
    a, b = regs[s1], regs[s2]
    touch(s1)
    touch(s2)
    if op == "+":
      res = a + b
    elif op == "-":
      res = a - b
    elif op == "*":
      res = a * b
    elif op == "/":
      res = a // b
    regs[d] = res
    touch(d)
    if res in target_set:
      found_targets.add(res)
    return d

  # 1. Temel Sabitler: 1, 2, 4, 16, 256
  idx_one = n
  emit("/", 0, 0, idx_one)
  protected.add(idx_one)

  # Sabitler sırayla büyür; bulmacanın limitini aşan ilk sabitte dur
  prev_idx = idx_one
  for offset, (op, const) in enumerate(
      (("+", 2), ("+", 4), ("*", 16), ("*", 256)), start=1
  ):
    if const > v_max:
      break
    const_idx = n + offset
    emit(op, prev_idx, prev_idx, const_idx)
    protected.add(const_idx)
    prev_idx = const_idx

  # 2. Büyük Başlangıç Çarpım Merdiveni
  if n >= 2:
    sorted_starts = sorted(range(n), key=lambda idx: regs[idx], reverse=True)
    p12 = regs[sorted_starts[0]] * regs[sorted_starts[1]]
    if p12 <= max_target and p12 <= v_max and p12 not in regs:
      reg_p12 = alloc_reg()
      emit("*", sorted_starts[0], sorted_starts[1], reg_p12)
      protected.add(reg_p12)

      if n >= 3:
        p123 = p12 * regs[sorted_starts[2]]
        if p123 <= max_target and p123 <= v_max and p123 not in regs:
          reg_p123 = alloc_reg()
          emit("*", reg_p12, sorted_starts[2], reg_p123)
          protected.add(reg_p123)

          if n >= 4:
            p1234 = p123 * regs[sorted_starts[3]]
            if p1234 <= max_target and p1234 <= 10**14 and p1234 not in regs:
              reg_p1234 = alloc_reg()
              emit("*", reg_p123, sorted_starts[3], reg_p1234)
              protected.add(reg_p1234)

  # 3. C(n, 2) ve C(n, 3) Kombinasyon Taraması (V11)
  if n >= 3:
    combo_candidates = []
    for k in (2, 3):
      if n < k:
        continue
      for comb in itertools.combinations(range(n), k):
        prod_c = 1
        for idx in comb:
          prod_c *= regs[idx]
        if 1 < prod_c <= max_target and prod_c <= v_max and prod_c not in regs:
          div_count = sum(1 for t in targets if t % prod_c == 0)
          if div_count >= 2:
            score_c = div_count * prod_c.bit_length() - (k - 1) * 4
            combo_candidates.append((score_c, prod_c, comb))

    combo_candidates.sort(reverse=True)
    added_combos = 0
    for _, prod_c, comb in combo_candidates:
      if added_combos >= 2:
        break
      if prod_c in regs:
        continue
      cur_reg = comb[0]
      for next_idx in comb[1:]:
        dst = alloc_reg(avoid_regs=(cur_reg, next_idx))
        emit("*", cur_reg, next_idx, dst)
        cur_reg = dst
      protected.add(cur_reg)
      added_combos += 1

  def build_iterative_binary(val, avoid=()):
    if val in regs:
      idx = regs.index(val)
      touch(idx)
      return idx

    acc_reg = alloc_reg(avoid)
    emit("*", idx_one, idx_one, acc_reg)

    max_bit = val.bit_length() - 1
    for b in range(max_bit - 1, -1, -1):
      emit("+", acc_reg, acc_reg, acc_reg)
      if (val >> b) & 1:
        emit("+", acc_reg, idx_one, acc_reg)
    return acc_reg

  def save_state():
    return (
        regs[:],
        last_used[:],
        step_clock[0],
        len(program),
        found_targets.copy(),
        euclid_useful.copy(),
    )

  def restore_state(state):
    r, lu, sc, plen, ft, eu = state
    regs[:] = r
    last_used[:] = lu
    step_clock[0] = sc
    del program[plen:]
    found_targets.clear()
    found_targets.update(ft)
    euclid_useful.clear()
    euclid_useful.update(eu)

  def build_value(val, avoid=(), depth=0):
    if val in regs:
      idx = regs.index(val)
      touch(idx)
      return idx

    active = [(i, v) for i, v in enumerate(regs) if v is not None]
    for i, a in active:
      for j, b in active:
        if a + b == val:
          dst = alloc_reg(avoid)
          return emit("+", i, j, dst)
        if a * b == val:
          dst = alloc_reg(avoid)
          return emit("*", i, j, dst)
        if a > b and a - b == val:
          dst = alloc_reg(avoid)
          return emit("-", i, j, dst)
        if b > 1 and a % b == 0 and a // b == val:
          dst = alloc_reg(avoid)
          return emit("/", i, j, dst)

    # Binom Kare Özdeşlikleri (V11)
    if val >= 4:
      root = math.isqrt(val)
      if root * root == val:
        for i, a in active:
          for j, b in active:
            if a + b == root:
              s_reg = alloc_reg(avoid)
              emit("+", i, j, s_reg)
              dst = alloc_reg(avoid + (s_reg,))
              return emit("*", s_reg, s_reg, dst)
            if a > b and a - b == root:
              d_reg = alloc_reg(avoid)
              emit("-", i, j, d_reg)
              dst = alloc_reg(avoid + (d_reg,))
              return emit("*", d_reg, d_reg, dst)

      for i, a in active:
        if a > 1 and a * a > val:
          diff_sq = a * a - val
          b_cand = math.isqrt(diff_sq)
          if b_cand > 0 and b_cand * b_cand == diff_sq and b_cand in regs:
            j = regs.index(b_cand)
            if a + b_cand <= v_max:
              sum_reg = alloc_reg(avoid + (i, j))
              emit("+", i, j, sum_reg)
              diff_reg = alloc_reg(avoid + (i, j, sum_reg))
              emit("-", i, j, diff_reg)
              dst = alloc_reg(avoid + (sum_reg, diff_reg))
              return emit("*", sum_reg, diff_reg, dst)

    if depth >= 14 or val < 16:
      return build_iterative_binary(val, avoid)

    candidates = []

    for i, x in active:
      if x <= 1 or x > val * 2:
        continue
      q, r = divmod(val, x)
      if q > 0 and q < val:
        cost_q = (
            0 if (q == 1 or q in regs) else (q.bit_length() + q.bit_count())
        )
        cost_r = (
            0 if (r == 0 or r in regs) else (r.bit_length() + r.bit_count())
        )
        score = cost_q + cost_r + (1 if q > 1 else 0) + (1 if r > 0 else 0)
        candidates.append((score, "reg", i, q, r, "+"))

      if r > 0:
        q2 = q + 1
        prod2 = q2 * x
        if prod2 <= v_max:
          r2 = prod2 - val
          if r2 < r and q2 < val:
            cost_q2 = (
                0
                if (q2 == 1 or q2 in regs)
                else (q2.bit_length() + q2.bit_count())
            )
            cost_r2 = 0 if (r2 in regs) else (r2.bit_length() + r2.bit_count())
            score2 = cost_q2 + cost_r2 + 2
            candidates.append((score2, "reg", i, q2, r2, "-"))

    limit = math.isqrt(val)
    for p in SMALL_PRIMES:
      if p > limit:
        break
      if p not in regs and val % p == 0:
        q = val // p
        if 1 < q < val:
          cost_p = p.bit_length() + p.bit_count()
          cost_q = 0 if (q in regs) else (q.bit_length() + q.bit_count())
          score_p = cost_p + cost_q + 1
          candidates.append((score_p, "prime", p, q, 0, "+"))

    if not candidates:
      return build_iterative_binary(val, avoid)

    candidates.sort(key=lambda c: c[0])

    def execute_candidate(cand):
      _, kind, x_or_p, q, r, sign = cand
      if kind == "prime":
        p = x_or_p
        p_reg = build_value(p, avoid, depth + 1)
        p_val = regs[p_reg]
        q_reg = build_value(q, avoid + (p_reg,), depth + 1)
        p_idx_now = regs.index(p_val) if p_val in regs else p_reg
        dst = alloc_reg(avoid + (q_reg, p_idx_now))
        return emit("*", q_reg, p_idx_now, dst)

      x_idx = x_or_p
      x_val = regs[x_idx]
      if q == 1:
        prod_reg = x_idx
      else:
        q_reg = build_value(q, avoid + (x_idx,), depth + 1)
        x_idx_now = regs.index(x_val) if x_val in regs else x_idx
        prod_reg = alloc_reg(avoid + (q_reg, x_idx_now))
        emit("*", q_reg, x_idx_now, prod_reg)

      if r == 0:
        return prod_reg

      prod_val = regs[prod_reg]
      r_reg = build_value(r, avoid + (prod_reg,), depth + 1)

      if r > 256:
        if len(euclid_useful) >= 12:
          euclid_useful.pop()
        euclid_useful.add(r)

      if regs[prod_reg] != prod_val:
        prod_reg = build_value(prod_val, avoid + (r_reg,), depth + 1)

      dst = alloc_reg(avoid + (prod_reg, r_reg))
      return emit(sign, prod_reg, r_reg, dst)

    # V21: En üst seviyede (depth == 0) en iyi 20 adayı dene
    if depth == 0 and len(candidates) > 1:
      base_state = save_state()
      best_len = float("inf")
      best_cand = candidates[0]
      base_plen = len(program)

      for cand in candidates[:20]:
        execute_candidate(cand)
        used_steps = len(program) - base_plen
        if used_steps < best_len:
          best_len = used_steps
          best_cand = cand
        restore_state(base_state)

      return execute_candidate(best_cand)

    return execute_candidate(candidates[0])

  # V9 EKOK Kuralı
  if n >= 2:
    lcm_added = 0
    for i in range(n):
      for j in range(i + 1, n):
        if lcm_added >= 2:
          break
        a, b = regs[i], regs[j]
        g = math.gcd(a, b)
        if g > 1:
          lcm_val = (a * b) // g
          divisible_targets = sum(1 for t in targets if t % lcm_val == 0)
          if (
              divisible_targets >= 2
              and lcm_val <= max_target
              and lcm_val not in regs
              and a * b <= v_max
          ):
            g_reg = build_value(g)
            prod_reg = alloc_reg(avoid_regs=(g_reg,))
            emit("*", i, j, prod_reg)
            lcm_reg = alloc_reg(avoid_regs=(g_reg, prod_reg))
            emit("/", prod_reg, g_reg, lcm_reg)
            protected.add(lcm_reg)
            lcm_added += 1

  def estimate_target_cost(val, active_vals, active_set):
    if val in active_set:
      return 0.0

    for i, a in enumerate(active_vals):
      for j in range(i, len(active_vals)):
        b = active_vals[j]
        if a + b == val or a * b == val:
          return 1.0
        if a != b and abs(a - b) == val:
          return 1.0
        if b > 1 and a % b == 0 and a // b == val:
          return 1.0
        if a > 1 and b % a == 0 and b // a == val:
          return 1.0

    best = float(val.bit_length() + val.bit_count())
    for x in active_vals:
      if x <= 1 or x > val * 2:
        continue
      q, r = divmod(val, x)
      if 0 < q < val:
        cq = (
            0
            if (q == 1 or q in active_set)
            else (q.bit_length() + q.bit_count())
        )
        cr = (
            0
            if (r == 0 or r in active_set)
            else (r.bit_length() + r.bit_count())
        )
        sc = cq + cr + (1 if q > 1 else 0) + (1 if r > 0 else 0)
        if sc < best:
          best = sc
      if r > 0:
        q2 = q + 1
        prod2 = q2 * x
        if prod2 <= v_max:
          r2 = prod2 - val
          if r2 < r and q2 < val:
            cq2 = (
                0
                if (q2 == 1 or q2 in active_set)
                else (q2.bit_length() + q2.bit_count())
            )
            cr2 = (
                0 if (r2 in active_set) else (r2.bit_length() + r2.bit_count())
            )
            sc2 = cq2 + cr2 + 2
            if sc2 < best:
              best = sc2
    return best

  remaining_targets = set(targets) - found_targets

  while remaining_targets:
    active_vals = [v for v in regs if v is not None]
    active_set = set(active_vals)

    hub_values.clear()
    for t in remaining_targets:
      if any(other != t and other % t == 0 for other in remaining_targets):
        hub_values.add(t)

    def target_priority(t):
      cost = estimate_target_cost(t, active_vals, active_set)
      div_hub_count = sum(
          1 for other in remaining_targets if other != t and other % t == 0
      )
      return (cost - 0.5 * div_hub_count, t)

    next_T = min(remaining_targets, key=target_priority)
    build_value(next_T)
    remaining_targets -= found_targets

  return program


def main():
  input_file = "/home/ali/Desktop/python_sources/puzzles.csv"
  output_file = "/home/ali/Desktop/python_sources/submission_v22.csv"

  total_steps = 0
  solved_count = 0

  with open(input_file, mode="r", encoding="utf-8") as infile, open(
      output_file, mode="w", encoding="utf-8", newline=""
  ) as outfile:
    reader = csv.DictReader(infile)
    writer = csv.writer(outfile)
    writer.writerow(["id", "program"])

    for row in reader:
      pid = row["id"]
      starts = ast.literal_eval(row["starting_values"])
      targets = ast.literal_eval(row["targets"])

      v_max = int(row["value_limit"])

      prog = solve_puzzle_v21(starts, targets, v_max)
      is_valid, msg, steps = verify_program(starts, targets, prog, v_max)

      if not is_valid:
        print(f"[HATA] {pid}: {msg}")
        break

      total_steps += steps
      solved_count += 1
      writer.writerow([pid, json.dumps(prog)])

      if solved_count % 100 == 0:
        print(f"{solved_count}/1000 tamamlandı | Şu anki toplam: {total_steps}")

  print(f"Tamamlanan Bulmaca: {solved_count}")
  print(f"V22 Toplam Skor (Adım Sayısı): {total_steps}")


if __name__ == "__main__":
  main()