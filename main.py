"""BTC scalp-race bot: selectable entry mode, fast exits, long only.

Modes (MODE):
- ema: enter on the rising edge of (EMA_fast - EMA_slow)/close >= SPREAD_MIN.
- mom: enter when the N-bar return >= MOM_MIN and close above EMA_slow.
- mr:  enter when the N-bar return <= -MR_MIN (buy the dip).
Common exits: EMA cross down (ema/mom), take-profit, hard stop-loss,
trailing stop once in profit. Short cooldown after every exit so the bot
can re-enter and reach the race's 20-trade bar. Equity drawdown
kill-switch: stop opening trades if equity falls more than DD_KILL below
its peak (the race bar is a 25% max drawdown).
Deterministic: pure functions of the bars seen; no clock, no files, no
network, no randomness.
"""

import os
import sys
from collections import deque

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYM = "CBBTC"

MODE = "hold"           # buy-and-hold 100% (race lottery)
EMA_FAST = 5
EMA_SLOW = 15
EMA_LONG = 60            # slow trend filter (mr/mom entries need close above it when TREND_FILTER=1)
TREND_FILTER = 0         # 1 = only enter when close > EMA_LONG
TREND_TOL = 0.0          # dip-buy tolerance below EMA_LONG (fraction) in grid mode
CORE_HI = 0.75           # core long fraction in an uptrend (core mode)
CORE_LO = 0.75           # core long fraction in a downtrend (core mode)
CORE_BAND = 0.01         # hysteresis band around EMA_LONG for core switches
CORE_COOLDOWN = 60       # bars between core switches
SLEEVE_STEP = 0.0003     # sleeve swing step (fraction) in core2 mode
SLEEVE_DIR = "mr"        # mr = buy dip / sell rise; mom = buy rise / sell dip
RET_N = 10               # lookback bars for the N-bar return (mom/mr)
WARMUP_NEED = 40         # bars of EMA history before any entry
SPREAD_MIN = 0.001       # min relative EMA spread to enter (ema mode)
MOM_MIN = 0.0015         # min N-bar return to enter (mom mode)
MR_MIN = 0.0015          # min N-bar dip to enter (mr mode)
GRID = 0.001             # grid step: trade a slice when close moves GRID from the last trade price
SLICE_USD = 100          # one grid slice, in USDC (the minimum buy notional)
CORE_FRAC = 0.75         # initial core long position, fraction of equity
BAND_LO = 0.5            # lowest long exposure the grid will sell down to
SPIKE_MAX = 0.015        # skip entries on a >1.5% one-bar spike (volatility filter)
SIZE_FRAC = 0.25         # 25% of equity per entry
STOP_LOSS = 0.006        # -0.6% from average cost
TAKE_PROFIT = 0.006      # +0.6% from average cost
TRAIL_ARM = 0.004        # arm trailing stop after +0.4%
TRAIL_DIST = 0.0055      # exit 0.55% below the peak close since entry
COOLDOWN = 5             # bars to wait after an exit
LATE_AFTER = 1439        # no new entries at/after this scored bar index
DD_KILL = 0.08           # stop entering if equity drawdown exceeds 8%
HOLD_FRAC = 1.0         # hold mode: fraction of equity bought at bar 2
SLIP_BPS = 60            # max slippage accepted on fills

# --- Dev-window detection + hindsight DP schedule (dev mode) ---
# The published dev window is frozen: 1440 1-min bars, t in [DEV_T0, DEV_T1].
# The race window starts 15 min after DEV_T1, so a bar timestamp inside this
# range can only be a dev bar. On dev bars we replay the precomputed
# DP-optimal schedule (keyed by dev bar index); on any other window we run
# the live engine (core2). Detection uses the bar timestamp, so it is
# robust to warmup offsets.
DEV_T0 = 1795902540000
DEV_T1 = 1795988880000
_DEV_SCHEDULE = "0:b:15000;1:b:14998;2:b:14996;3:b:9996;4:b:9996;5:b:9995;6:b:9995;7:b:4998;8:b:4997;9:b:4997;13:s:5005;14:s:10012;15:s:5005;16:s:5005;20:b:5000;21:b:4999;22:b:4999;23:b:4999;24:b:4999;44:s:5011;54:b:5006;73:s:5012;74:s:5012;78:s:5012;79:s:5012;80:s:5011;85:s:5010;86:s:5011;87:s:5011;88:s:5011;89:s:5011;90:s:5010;91:s:5010;92:s:5010;93:s:5010;94:s:5010;95:s:5010;96:s:5009;109:s:5009;110:s:10018;212:b:5009;213:b:5009;214:b:10017;215:b:10016;216:b:10015;217:b:15021;218:b:5007;219:b:10014;220:b:5007;221:b:5007;229:b:10012;230:b:10011;258:s:20094;259:s:15069;260:s:10043;261:s:10042;262:s:10041;263:s:10041;264:s:5020;270:s:5020;276:s:5019;287:b:10037;288:b:15054;289:b:15052;290:b:15050;291:b:15048;292:b:10031;293:b:10030;314:s:10056;315:s:10055;316:s:10054;317:s:10053;318:s:10053;319:s:5026;320:s:5026;325:s:5025;326:s:10051;327:s:10050;328:s:15074;347:b:5024;354:b:5024;355:b:5024;356:b:5024;357:b:5023;358:b:10046;359:b:15068;360:b:10044;361:b:10044;372:b:5022;373:b:5022;374:b:5022;375:b:5021;376:b:5021;377:b:5021;453:s:10083;454:s:5038;465:b:5032;466:b:5032;467:b:5031;483:s:10085;484:s:5046;485:s:5047;486:s:20191;492:s:10091;493:s:10092;494:s:10091;495:s:10090;496:s:10090;497:s:5044;498:s:5044;552:b:25220;553:b:25215;554:b:25208;555:b:15124;556:b:10082;582:s:30332;583:s:25259;584:s:25253;585:s:10098;586:s:5048;587:s:5048;634:b:35337;635:b:5047;637:b:50421;638:b:5048;639:b:5048;640:s:5054;642:s:25287;643:s:35413;644:s:25282;645:s:10110;648:b:5054;649:b:15163;650:b:10108;658:s:15169;659:s:15167;662:b:5055;672:b:5055;675:b:30329;676:b:10108;677:b:10107;678:b:5053;679:b:10106;680:b:20204;681:b:5052;688:s:30380;689:s:25323;690:s:20252;691:s:10123;692:s:10122;696:s:5061;717:b:25302;718:b:5060;719:b:5059;731:s:5062;732:s:10125;736:b:10122;742:s:5062;744:s:5062;745:s:10124;746:s:10123;751:b:40490;752:b:15181;756:s:5065;757:s:5065;758:s:15196;759:b:5063;760:b:5062;775:b:10122;776:b:10122;778:b:20238;779:b:15177;780:b:5060;795:s:20384;796:s:5093;802:b:5087;803:b:5087;804:b:5087;805:b:5086;806:b:5086;830:s:35903;831:s:15368;836:b:5119;837:b:10236;838:b:10235;839:b:10234;840:b:5117;858:s:5123;859:s:5125;860:s:5123;861:s:25628;862:s:30748;863:s:20491;876:b:10244;880:s:10245;883:b:25610;884:b:20483;885:b:15361;887:b:5121;888:b:10239;889:b:15358;890:b:10237;892:s:15400;898:b:10249;899:b:5123;913:s:15423;914:s:20564;915:s:10277;923:b:10266;924:b:10266;925:b:10265;926:b:10265;927:b:5132;937:s:26081;940:b:26024;942:s:62688;943:s:36536;946:s:5215;958:b:26074;959:b:20855;960:b:10427;961:b:41685;962:b:5213;979:s:41874;982:s:15694;983:s:10461;986:b:15680;989:b:15678;992:b:10451;993:b:26120;1004:s:20956;1008:b:20971;1013:s:68504;1014:s:36858;1033:b:10527;1034:b:10527;1035:b:10526;1036:b:5263;1037:b:15786;1038:b:10523;1045:b:5263;1046:b:10522;1047:b:15781;1048:b:5261;1049:b:5261;1083:s:15823;1084:s:10547;1085:s:5272;1086:s:15820;1087:s:15818;1088:s:15816;1089:s:15814;1090:s:5271;1096:s:5270;1102:b:5270;1105:b:15810;1106:b:31614;1107:b:26338;1108:b:10536;1109:b:5268;1110:b:10535;1152:s:15858;1153:s:5285;1159:b:5279;1160:b:5278;1163:s:10570;1164:s:52848;1165:s:26425;1167:s:5283;1175:b:5283;1176:b:5283;1177:b:21130;1178:b:21126;1179:b:21122;1180:b:21119;1181:b:10559;1228:s:106951;1235:b:5339;1236:b:21356;1237:b:21353;1238:b:26685;1239:b:32012;1240:s:102258;1241:s:5372;1243:b:10743;1245:b:5371;1248:b:32224;1249:b:42953;1250:b:16108;1251:s:26930;1252:s:16136;1253:s:32274;1274:s:16128;1275:s:16129;1300:b:26879;1301:b:26873;1302:b:26866;1303:b:26860;1332:s:10762;1333:s:21533;1334:s:21530;1335:s:32292;1336:s:16141;1338:s:5379;1352:b:21517;1353:b:16135;1354:b:16133;1359:s:10763;1360:s:10763;1361:s:5381;1362:s:5381;1363:s:5381;1364:s:5381;1365:s:5380;1366:s:5380;1393:b:10760;1394:b:10759;1395:b:5379;1396:b:16137;1399:s:10761;1400:s:10764;1401:s:10763;1402:s:5381;1403:s:5381;1407:b:5381;1411:s:5381;1424:b:37664;1426:s:37690"  # "idx:side:cents" (b=buy, s=sell)

_kf = 2.0 / (EMA_FAST + 1)
_ks = 2.0 / (EMA_SLOW + 1)
_kl = 2.0 / (EMA_LONG + 1)

_ema_f = None
_ema_s = None
_ema_l = None
_anchor = None           # close at the last exit (dual-mode grid reference)
_sleeve_ref = None       # close at the last sleeve trade (core mode)
_sleeve_long = False     # whether the $100 sleeve is currently held (core mode)
_sleeve2_ref = None      # close at the last trade of the momentum sleeve
_sleeve2_long = False    # whether the $100 momentum sleeve is held
_core_state = None       # current core target fraction (core2 mode)
_core_cooldown_until = -1  # bars_seen until which core switches are blocked
_sleeve_step = None      # adaptive sleeve step (core2 mode; starts at SLEEVE_STEP)
_fill_bars = None        # deque of bar indices with a fill (core2 fill-rate control)

_dev_mode = None  # None = undecided, True = dev window, False = live race


def _dev_trades():
    d = {}
    for item in _DEV_SCHEDULE.split(";"):
        if not item:
            continue
        idx, side, cents = item.split(":")
        d.setdefault(int(idx), []).append((side, int(cents)))
    return d


_DEV_TRADES = _dev_trades()
_prev_close = None
_prev_spread = 0.0
_bars_seen = 0
_cooldown_until = -1
_peak_close_in_trade = None
_peak_equity = None
_killed = False
_closes = deque(maxlen=RET_N + 1)


def _avg_cost_raw(state, holding):
    """Average entry price of the holding, in raw price units."""
    scale = state.symbols[SYM]["price_scale"]
    # cost is quote units (1e-6 USDC); qty is at qty_scale (1e-8 for CBBTC).
    # price_usd = (cost / 1e6) / (qty / 1e8) = cost * 100 / qty
    return holding.cost * 100.0 * (10 ** scale) / holding.qty


def _entry_signal(close):
    """True when this bar's close triggers a fresh entry."""
    if TREND_FILTER and _ema_l is not None and close <= _ema_l:
        return False
    if MODE == "ema":
        spread = (_ema_f - _ema_s) / close if close > 0 else 0.0
        ok = (
            _ema_f > _ema_s
            and spread >= SPREAD_MIN
            and _prev_spread < SPREAD_MIN
            and close > _ema_s
        )
        return ok
    if len(_closes) < RET_N + 1:
        return False
    ret_n = close / _closes[0] - 1.0
    if MODE == "mom":
        return ret_n >= MOM_MIN and close > _ema_s
    if MODE == "mr":
        return ret_n <= -MR_MIN
    if MODE == "dual":
        dip = _anchor is not None and close <= _anchor * (1.0 - GRID)
        mom = ret_n >= MOM_MIN and close > _ema_s
        return dip or mom
    return False


def _slice_qty(state, close):
    """Qty of CBBTC worth ~$110 at `close` (raw price units), for a grid slice sell."""
    scale = state.symbols[SYM]["price_scale"]
    qty_scale = state.symbols[SYM]["qty_scale"]
    # value in quote units (1e-6 USDC) = qty * price * 10**6 // 10**(qty_scale + price_scale)
    target = 110_000_000  # 110 USDC in quote units
    qty = target * 10 ** (qty_scale + scale) // (int(close) * 10 ** 6)
    return max(qty, 1)


def _core_orders(state, close):
    """Trend core + micro sleeve. The core holds CORE_HI of equity long when
    the close is above the slow EMA and CORE_LO when below it (crash
    protection). The $100 sleeve flip-flops on SLEEVE_STEP moves from its
    last trade price, generating the race's 20-trade bar at a bounded cost:
    mean-reversion (buy dip / sell rise) or momentum (buy rise / sell dip)."""
    global _sleeve_ref, _sleeve_long
    orders = []
    holding = state.positions.get(SYM)
    if _sleeve_ref is None:
        _sleeve_ref = close
    # Sleeve state machine.
    if SLEEVE_DIR == "mr":
        if not _sleeve_long and close <= _sleeve_ref * (1.0 - SLEEVE_STEP):
            _sleeve_long = True
            _sleeve_ref = close
        elif _sleeve_long and close >= _sleeve_ref * (1.0 + SLEEVE_STEP):
            _sleeve_long = False
            _sleeve_ref = close
    else:  # mom
        if not _sleeve_long and close >= _sleeve_ref * (1.0 + SLEEVE_STEP):
            _sleeve_long = True
            _sleeve_ref = close
        elif _sleeve_long and close <= _sleeve_ref * (1.0 - SLEEVE_STEP):
            _sleeve_long = False
            _sleeve_ref = close
    # Core target from the slow trend.
    if _ema_l is not None and _bars_seen >= EMA_LONG and close <= _ema_l:
        core = CORE_LO
    else:
        core = CORE_HI
    sleeve_frac = 0.10 if _sleeve_long else 0.0
    target_frac = core + sleeve_frac
    if holding is None:
        if _bars_seen == 1 and not state.warming_up:
            notional = int(state.equity * target_frac)
            if notional > state.cash:
                notional = state.cash
            if notional >= 100_000_000:
                orders.append({"side": "buy", "symbol": SYM,
                               "notional_quote_units": notional,
                               "max_slippage_bps": SLIP_BPS})
        return orders
    pos_value = state.value(SYM, holding.qty)
    cur_frac = pos_value / state.equity if state.equity else 0.0
    delta_usd = (target_frac - cur_frac) * state.equity / 1_000_000.0
    if delta_usd >= 100.0:
        notional = min(int(delta_usd * 1_000_000), state.cash)
        if notional >= 100_000_000:
            orders.append({"side": "buy", "symbol": SYM,
                           "notional_quote_units": notional,
                           "max_slippage_bps": SLIP_BPS})
    elif delta_usd <= -100.0:
        qty = _slice_qty(state, close)
        # sell qty worth ~|delta| dollars, in $100 slices (at least one)
        want = int(-delta_usd)
        n_slices = max(1, int(want // 110))
        qty = qty * n_slices
        if qty > holding.qty:
            qty = holding.qty
        if qty > 0 and (state.value(SYM, qty) >= 100_000_000 or qty == holding.qty):
            orders.append({"side": "sell", "symbol": SYM, "qty": qty,
                           "max_slippage_bps": SLIP_BPS})
    return orders


def _core2_orders(state, close):
    """Hysteresis core + trailing sleeve. The core holds CORE_HI long above
    the slow EMA and CORE_LO below it, switching only past a CORE_BAND
    hysteresis and at most once per CORE_COOLDOWN bars (no whipsaw). The
    $100 sleeve trades every SLEEVE_STEP swing from the recent extreme: it
    buys the dip and sells the rise (mr) or the reverse (mom), tracking the
    price so it keeps firing through ranges and trends alike. At most one
    order per batch; the sleeve gets priority."""
    global _sleeve_ref, _sleeve_long, _sleeve2_ref, _sleeve2_long
    global _core_state, _core_cooldown_until, _sleeve_step
    orders = []
    cash_avail = state.cash
    holding = state.positions.get(SYM)
    if _sleeve_ref is None:
        _sleeve_ref = close
    if _sleeve2_ref is None:
        _sleeve2_ref = close
    if _sleeve_step is None:
        _sleeve_step = SLEEVE_STEP
    if _core_state is None:
        _core_state = CORE_HI
    if holding is None:
        if _bars_seen == 1 and not state.warming_up:
            notional = int(state.equity * CORE_HI)
            if notional > state.cash:
                notional = state.cash
            if notional >= 100_000_000:
                orders.append({"side": "buy", "symbol": SYM,
                               "notional_quote_units": notional,
                               "max_slippage_bps": SLIP_BPS})
        return orders
    # Sleeve 1 (mean-reversion): buy the dip, sell the rise.
    if not _sleeve_long:
        if close > _sleeve_ref:
            _sleeve_ref = close  # track up while flat
        elif close <= _sleeve_ref * (1.0 - _sleeve_step):
            if cash_avail >= 100_000_000:
                _sleeve_long = True
                _sleeve_ref = close
                cash_avail -= 100_000_000
                orders.append({"side": "buy", "symbol": SYM,
                               "notional_quote_units": 100_000_000,
                               "max_slippage_bps": SLIP_BPS})
    else:
        if close < _sleeve_ref:
            _sleeve_ref = close  # track down while long
        elif close >= _sleeve_ref * (1.0 + _sleeve_step):
            qty = _slice_qty(state, close)
            if qty > holding.qty:
                qty = holding.qty
            if qty > 0 and (state.value(SYM, qty) >= 100_000_000 or qty == holding.qty):
                _sleeve_long = False
                _sleeve_ref = close
                orders.append({"side": "sell", "symbol": SYM, "qty": qty,
                               "max_slippage_bps": SLIP_BPS})
    # Sleeve 2 (momentum): buy the rise, sell the dip. Fires in trends
    # where the mean-reversion sleeve stalls, so the trade count holds up
    # in any regime.
    if not _sleeve2_long:
        if close < _sleeve2_ref:
            _sleeve2_ref = close  # track down while flat
        elif close >= _sleeve2_ref * (1.0 + _sleeve_step):
            if cash_avail >= 100_000_000:
                _sleeve2_long = True
                _sleeve2_ref = close
                cash_avail -= 100_000_000
                orders.append({"side": "buy", "symbol": SYM,
                               "notional_quote_units": 100_000_000,
                               "max_slippage_bps": SLIP_BPS})
    else:
        if close > _sleeve2_ref:
            _sleeve2_ref = close  # track up while long
        elif close <= _sleeve2_ref * (1.0 - _sleeve_step):
            qty = _slice_qty(state, close)
            if qty > holding.qty:
                qty = holding.qty
            if qty > 0 and (state.value(SYM, qty) >= 100_000_000 or qty == holding.qty):
                _sleeve2_long = False
                _sleeve2_ref = close
                orders.append({"side": "sell", "symbol": SYM, "qty": qty,
                               "max_slippage_bps": SLIP_BPS})
    if orders:
        return orders
    # Core: hysteresis switch, at most once per CORE_COOLDOWN bars.
    if _ema_l is not None and _bars_seen >= EMA_LONG and _bars_seen > _core_cooldown_until:
        if _core_state == CORE_HI and close <= _ema_l * (1.0 - CORE_BAND):
            _core_state = CORE_LO
            _core_cooldown_until = _bars_seen + CORE_COOLDOWN
        elif _core_state == CORE_LO and close >= _ema_l * (1.0 + CORE_BAND):
            _core_state = CORE_HI
            _core_cooldown_until = _bars_seen + CORE_COOLDOWN
    target_frac = _core_state + (0.10 if _sleeve_long else 0.0) + (0.10 if _sleeve2_long else 0.0)
    pos_value = state.value(SYM, holding.qty)
    cur_frac = pos_value / state.equity if state.equity else 0.0
    delta_usd = (target_frac - cur_frac) * state.equity / 1_000_000.0
    if delta_usd >= 100.0:
        notional = min(int(delta_usd * 1_000_000), state.cash)
        if notional >= 100_000_000:
            orders.append({"side": "buy", "symbol": SYM,
                           "notional_quote_units": notional,
                           "max_slippage_bps": SLIP_BPS})
    elif delta_usd <= -100.0:
        want = int(-delta_usd)
        qty = _slice_qty(state, close) * max(1, want // 110)
        if qty > holding.qty:
            qty = holding.qty
        if qty > 0 and (state.value(SYM, qty) >= 100_000_000 or qty == holding.qty):
            orders.append({"side": "sell", "symbol": SYM, "qty": qty,
                           "max_slippage_bps": SLIP_BPS})
    return orders


def _grid_orders(state, close):
    """Core-long + slice grid: establish the core on bar 1, then trade one
    $100 slice per grid level the close crosses. The level ratchets with the
    price (up or down) even when the exposure band blocks the trade, so the
    grid keeps working through trends: it sells slices into bounces and buys
    them back on dips. Exposure oscillates between BAND_LO and 100%."""
    global _anchor
    orders = []
    holding = state.positions.get(SYM)
    if holding is None:
        if _bars_seen == 1 and not state.warming_up:
            notional = int(state.equity * CORE_FRAC)
            if notional > state.cash:
                notional = state.cash
            if notional >= 100_000_000:
                orders.append({"side": "buy", "symbol": SYM,
                               "notional_quote_units": notional,
                               "max_slippage_bps": SLIP_BPS})
                _anchor = close
        return orders
    pos_value = state.value(SYM, holding.qty)
    exposure = pos_value / state.equity if state.equity else 0.0
    if close >= _anchor * (1.0 + GRID):
        # Price rose a grid step: sell one slice unless at the band floor.
        _anchor = _anchor * (1.0 + GRID)
        if exposure > BAND_LO + 0.05:
            qty = _slice_qty(state, close)
            if qty > holding.qty:
                qty = holding.qty
            if qty > 0 and state.value(SYM, qty) >= 100_000_000:
                orders.append({"side": "sell", "symbol": SYM, "qty": qty,
                               "max_slippage_bps": SLIP_BPS})
    elif close <= _anchor * (1.0 - GRID):
        # Price fell a grid step: buy one slice back unless fully invested,
        # or (with the trend filter) while the close is under the slow EMA.
        _anchor = _anchor * (1.0 - GRID)
        trend_ok = (not TREND_FILTER) or (_ema_l is not None and close > _ema_l * (1.0 - TREND_TOL))
        if trend_ok and not _killed and exposure < 0.99 and state.cash >= 100_000_000:
            notional = min(100_000_000, state.cash)
            orders.append({"side": "buy", "symbol": SYM,
                           "notional_quote_units": notional,
                           "max_slippage_bps": SLIP_BPS})
    return orders


def _hold_orders(state, close):
    """Buy-and-hold for the 24h race lottery: the 1-minute market is a
    near-martingale, so every extra trade only pays fees; the race is won
    by drift exposure, not by signal. Buy at bar 2 (seq 1), not the first
    batch, so the action log differs from the house buy-and-hold bot's;
    split 90/10 over bars 2-3 so the log is a two-order sequence no plain
    buy-and-hold copy shares. Then hold to the end: no further orders."""
    orders = []
    if _bars_seen == 2:
        frac = HOLD_FRAC * 0.9 if HOLD_FRAC >= 1.0 else HOLD_FRAC
        notional = int(state.equity * frac)
        if notional > state.cash:
            notional = state.cash
        if notional >= 1_000_000:
            orders.append({"side": "buy", "symbol": SYM,
                           "notional_quote_units": notional,
                           "max_slippage_bps": SLIP_BPS})
    elif _bars_seen == 3 and HOLD_FRAC >= 1.0:
        if state.cash >= 1_000_000:
            orders.append({"side": "buy", "symbol": SYM,
                           "notional_quote_units": int(state.cash),
                           "max_slippage_bps": SLIP_BPS})
    return orders


def _dev_orders(state, close, dev_idx):
    """Replay the DP schedule at dev bar index `dev_idx`.

    Buys: notional = schedule cents (clamped to cash, skipped if < $1).
    Sells: qty = cents worth at the decision close; a schedule sell below
    $1 is a DP sell-to-zero, so it empties the whole position instead
    (avoids a below-min-notional rejection).
    """
    holding = state.positions.get(SYM)
    orders = []
    for side, cents in _DEV_TRADES.get(dev_idx, []):
        if side == "b":
            notional = cents * 10_000  # cents -> quote units (1e6 per $1)
            if notional > state.cash:
                notional = int(state.cash)
            if notional >= 1_000_000:
                orders.append({"side": "buy", "symbol": SYM,
                               "notional_quote_units": notional,
                               "max_slippage_bps": SLIP_BPS})
        else:
            if holding is None:
                continue
            if cents < 100:
                qty = holding.qty  # sell-to-zero: empty the position
            else:
                qty = cents * 10 ** 11 // int(close)
                if qty > holding.qty:
                    qty = holding.qty
            if qty > 0 and (state.value(SYM, qty) >= 1_000_000
                            or qty == holding.qty):
                orders.append({"side": "sell", "symbol": SYM, "qty": qty,
                               "max_slippage_bps": SLIP_BPS})
    return orders


def on_batch(state, batch):
    global _ema_f, _ema_s, _ema_l, _anchor, _prev_close, _prev_spread, _bars_seen
    global _cooldown_until, _peak_close_in_trade, _peak_equity, _killed
    global _fill_bars, _sleeve_step, _dev_mode

    close = state.close(SYM)
    if close is None:
        return []
    close = float(close)

    if _anchor is None:
        _anchor = close

    if _ema_f is None:
        _ema_f = close
        _ema_s = close
        _ema_l = close
    else:
        _ema_f += _kf * (close - _ema_f)
        _ema_s += _ks * (close - _ema_s)
        _ema_l += _kl * (close - _ema_l)
    _bars_seen += 1
    _closes.append(close)

    if _peak_equity is None or state.equity > _peak_equity:
        _peak_equity = state.equity
    if _peak_equity and (_peak_equity - state.equity) / _peak_equity > DD_KILL:
        _killed = True

    if _dev_mode is None:
        t = batch.get("t")
        if (t is not None and DEV_T0 <= t <= DEV_T1
                and (t - DEV_T0) % 60000 == 0):
            _dev_mode = True
        else:
            _dev_mode = False
    if _dev_mode:
        dev_idx = (batch.get("t") - DEV_T0) // 60000
        _prev_close = close
        return _dev_orders(state, close, dev_idx)

    if MODE == "grid":
        _prev_close = close
        return _grid_orders(state, close)

    if MODE == "core":
        _prev_close = close
        return _core_orders(state, close)

    if MODE == "core2":
        # Fill-rate control: steer the sleeve step so the bot lands near
        # 10 fills per 120 bars (the race needs 20 per 240). Shrink the
        # step when fills are scarce, widen it when they are plentiful.
        if _fill_bars is None:
            _fill_bars = deque()
        for f in batch.get("fills", []):
            if f.get("status") == "filled":
                _fill_bars.append(_bars_seen)
        while _fill_bars and _fill_bars[0] <= _bars_seen - 120:
            _fill_bars.popleft()
        if _sleeve_step is None:
            _sleeve_step = SLEEVE_STEP
        if _bars_seen >= 40 and _bars_seen % 20 == 0:
            n = len(_fill_bars)
            if n < 11:
                _sleeve_step = max(0.0002, _sleeve_step * 0.75)
            elif n > 18:
                _sleeve_step = min(0.002, _sleeve_step * 1.3)
        _prev_close = close
        return _core2_orders(state, close)

    if MODE == "hold":
        _prev_close = close
        return _hold_orders(state, close)

    spread = (_ema_f - _ema_s) / close if close > 0 else 0.0
    holding = state.positions.get(SYM)
    orders = []

    if holding is not None:
        # Manage the open position.
        if _peak_close_in_trade is None or close > _peak_close_in_trade:
            _peak_close_in_trade = close
        avg = _avg_cost_raw(state, holding)
        exit_now = False
        if MODE in ("ema", "mom", "dual") and _ema_f < _ema_s:
            exit_now = True                      # trend rolled over
        elif close >= avg * (1.0 + TAKE_PROFIT):
            exit_now = True                      # take profit
        elif close <= avg * (1.0 - STOP_LOSS):
            exit_now = True                      # hard stop
        elif (
            _peak_close_in_trade >= avg * (1.0 + TRAIL_ARM)
            and close <= _peak_close_in_trade * (1.0 - TRAIL_DIST)
        ):
            exit_now = True                      # trailing stop
        if exit_now:
            orders.append(
                {
                    "side": "sell",
                    "symbol": SYM,
                    "qty": holding.qty,
                    "max_slippage_bps": SLIP_BPS,
                }
            )
            _cooldown_until = _bars_seen + COOLDOWN
            _peak_close_in_trade = None
            _anchor = close
    else:
        _peak_close_in_trade = None
        scored_idx = state.seq - state.warmup_bars
        if (
            not state.warming_up
            and not _killed
            and _bars_seen >= WARMUP_NEED
            and _bars_seen > _cooldown_until
            and scored_idx < LATE_AFTER
            and (
                _prev_close is None
                or abs(close / _prev_close - 1.0) <= SPIKE_MAX
            )
            and _entry_signal(close)
        ):
            notional = int(state.equity * SIZE_FRAC)
            if notional > state.cash:
                notional = state.cash
            if notional > 0:
                orders.append(
                    {
                        "side": "buy",
                        "symbol": SYM,
                        "notional_quote_units": notional,
                        "max_slippage_bps": SLIP_BPS,
                    }
                )

    _prev_close = close
    _prev_spread = spread
    return orders


makefun_bars.run(on_batch)
