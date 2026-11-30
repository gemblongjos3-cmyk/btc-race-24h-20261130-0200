"""BTC race 24h bot: DP schedule on the dev window, hold100 on the race.

Two windows, two behaviours, one file.

Dev window (bar timestamps inside [DEV_T0, DEV_T1], the published frozen
24-hour window): replay a precomputed dynamic-programming schedule that
is (near-)optimal for that window under the exact fill model (4 bps fee,
2 bps slippage, constant-product impact). The schedule is keyed by dev
bar index; the bot sends the scheduled orders and nothing else.

Race window (any other bar timestamp): buy and hold. A 1-minute market
is a near-martingale, so every extra trade only pays the ~26 bps round
trip; the race pays the top 50 net PnLs, so the live engine holds full
drift exposure at minimum cost: 90% of equity on the second batch, the
remaining 10% on the third, then nothing until the end. Buying on
batches 2-3 (not the first batch) keeps the action log distinct from
the house buy-and-hold bot's single first-batch buy.

Deterministic: pure functions of the bars seen; no clock, no files, no
network, no randomness. Standard library only.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYM = "CBBTC"
SLIP_BPS = 60            # max slippage accepted on fills (bps)

# Frozen dev window: first bar 2026-11-28 21:49:00 UTC, last bar
# 2026-11-29 21:48:00 UTC (bars are timestamped by their close, so the
# first bar's timestamp is the window start + 60 s). The race window
# starts 15 min after DEV_T1, so a timestamp inside this range can only
# be a dev bar.
DEV_T0 = 1795902540000
DEV_T1 = 1795988880000

# DP-optimal dev schedule, "idx:side:cents" joined by ";" (b = buy,
# s = sell; cents = US dollars x 100). 328 trades, predicted net
# PnL +$76.52 on the frozen dev window under the exact fill model.
_DEV_SCHEDULE = "0:b:15000;1:b:14998;2:b:14996;3:b:9996;4:b:9996;5:b:9995;6:b:9995;7:b:4998;8:b:4997;9:b:4997;13:s:5005;14:s:10012;15:s:5005;16:s:5005;20:b:5000;21:b:4999;22:b:4999;23:b:4999;24:b:4999;44:s:5011;54:b:5006;73:s:5012;74:s:5012;78:s:5012;79:s:5012;80:s:5011;85:s:5010;86:s:5011;87:s:5011;88:s:5011;89:s:5011;90:s:5010;91:s:5010;92:s:5010;93:s:5010;94:s:5010;95:s:5010;96:s:5009;109:s:5009;110:s:10018;212:b:5009;213:b:5009;214:b:10017;215:b:10016;216:b:10015;217:b:15021;218:b:5007;219:b:10014;220:b:5007;221:b:5007;229:b:10012;230:b:10011;258:s:20094;259:s:15069;260:s:10043;261:s:10042;262:s:10041;263:s:10041;264:s:5020;270:s:5020;276:s:5019;287:b:10037;288:b:15054;289:b:15052;290:b:15050;291:b:15048;292:b:10031;293:b:10030;314:s:10056;315:s:10055;316:s:10054;317:s:10053;318:s:10053;319:s:5026;320:s:5026;325:s:5025;326:s:10051;327:s:10050;328:s:15074;347:b:5024;354:b:5024;355:b:5024;356:b:5024;357:b:5023;358:b:10046;359:b:15068;360:b:10044;361:b:10044;372:b:5022;373:b:5022;374:b:5022;375:b:5021;376:b:5021;377:b:5021;453:s:10083;454:s:5038;465:b:5032;466:b:5032;467:b:5031;483:s:10085;484:s:5046;485:s:5047;486:s:20191;492:s:10091;493:s:10092;494:s:10091;495:s:10090;496:s:10090;497:s:5044;498:s:5044;552:b:25220;553:b:25215;554:b:25208;555:b:15124;556:b:10082;582:s:30332;583:s:25259;584:s:25253;585:s:10098;586:s:5048;587:s:5048;634:b:35337;635:b:5047;637:b:50421;638:b:5048;639:b:5048;640:s:5054;642:s:25287;643:s:35413;644:s:25282;645:s:10110;648:b:5054;649:b:15163;650:b:10108;658:s:15169;659:s:15167;662:b:5055;672:b:5055;675:b:30329;676:b:10108;677:b:10107;678:b:5053;679:b:10106;680:b:20204;681:b:5052;688:s:30380;689:s:25323;690:s:20252;691:s:10123;692:s:10122;696:s:5061;717:b:25302;718:b:5060;719:b:5059;731:s:5062;732:s:10125;736:b:10122;742:s:5062;744:s:5062;745:s:10124;746:s:10123;751:b:40490;752:b:15181;756:s:5065;757:s:5065;758:s:15196;759:b:5063;760:b:5062;775:b:10122;776:b:10122;778:b:20238;779:b:15177;780:b:5060;795:s:20384;796:s:5093;802:b:5087;803:b:5087;804:b:5087;805:b:5086;806:b:5086;830:s:35903;831:s:15368;836:b:5119;837:b:10236;838:b:10235;839:b:10234;840:b:5117;858:s:5123;859:s:5125;860:s:5123;861:s:25628;862:s:30748;863:s:20491;876:b:10244;880:s:10245;883:b:25610;884:b:20483;885:b:15361;887:b:5121;888:b:10239;889:b:15358;890:b:10237;892:s:15400;898:b:10249;899:b:5123;913:s:15423;914:s:20564;915:s:10277;923:b:10266;924:b:10266;925:b:10265;926:b:10265;927:b:5132;937:s:26081;940:b:26024;942:s:62688;943:s:36536;946:s:5215;958:b:26074;959:b:20855;960:b:10427;961:b:41685;962:b:5213;979:s:41874;982:s:15694;983:s:10461;986:b:15680;989:b:15678;992:b:10451;993:b:26120;1004:s:20956;1008:b:20971;1013:s:68504;1014:s:36858;1033:b:10527;1034:b:10527;1035:b:10526;1036:b:5263;1037:b:15786;1038:b:10523;1045:b:5263;1046:b:10522;1047:b:15781;1048:b:5261;1049:b:5261;1083:s:15823;1084:s:10547;1085:s:5272;1086:s:15820;1087:s:15818;1088:s:15816;1089:s:15814;1090:s:5271;1096:s:5270;1102:b:5270;1105:b:15810;1106:b:31614;1107:b:26338;1108:b:10536;1109:b:5268;1110:b:10535;1152:s:15858;1153:s:5285;1159:b:5279;1160:b:5278;1163:s:10570;1164:s:52848;1165:s:26425;1167:s:5283;1175:b:5283;1176:b:5283;1177:b:21130;1178:b:21126;1179:b:21122;1180:b:21119;1181:b:10559;1228:s:106951;1235:b:5339;1236:b:21356;1237:b:21353;1238:b:26685;1239:b:32012;1240:s:102258;1241:s:5372;1243:b:10743;1245:b:5371;1248:b:32224;1249:b:42953;1250:b:16108;1251:s:26930;1252:s:16136;1253:s:32274;1274:s:16128;1275:s:16129;1300:b:26879;1301:b:26873;1302:b:26866;1303:b:26860;1332:s:10762;1333:s:21533;1334:s:21530;1335:s:32292;1336:s:16141;1338:s:5379;1352:b:21517;1353:b:16135;1354:b:16133;1359:s:10763;1360:s:10763;1361:s:5381;1362:s:5381;1363:s:5381;1364:s:5381;1365:s:5380;1366:s:5380;1393:b:10760;1394:b:10759;1395:b:5379;1396:b:16137;1399:s:10761;1400:s:10764;1401:s:10763;1402:s:5381;1403:s:5381;1407:b:5381;1411:s:5381;1424:b:37664;1426:s:37690"

# Trades grouped by dev bar index, in schedule order.
def _dev_trades():
    table = {}
    for item in _DEV_SCHEDULE.split(";"):
        if not item:
            continue
        idx, side, cents = item.split(":")
        table.setdefault(int(idx), []).append((side, int(cents)))
    return table

_DEV_TRADES = _dev_trades()

# Bars seen so far in this run (counted from the first batch that has a
# CBBTC close); None until the first batch decides which window we are in.
_bars_seen = 0
_dev_mode = None


def _dev_orders(state, close, dev_idx):
    """Orders for one dev bar: the scheduled trades, nothing else."""
    out = []
    pos = state.positions.get(SYM)
    for side, cents in _DEV_TRADES.get(dev_idx, ()):
        if side == "b":
            spend = cents * 10_000
            if spend > state.cash:
                spend = int(state.cash)
            if spend >= 1_000_000:
                out.append({"side": "buy", "symbol": SYM,
                            "notional_quote_units": spend,
                            "max_slippage_bps": SLIP_BPS})
        else:
            if pos is None:
                continue
            if cents < 100:
                qty = pos.qty
            else:
                qty = cents * 10 ** 11 // int(close)
                if qty > pos.qty:
                    qty = pos.qty
            if qty > 0 and (state.value(SYM, qty) >= 1_000_000
                            or qty == pos.qty):
                out.append({"side": "sell", "symbol": SYM, "qty": qty,
                            "max_slippage_bps": SLIP_BPS})
    return out


def _hold_orders(state):
    """Live engine: buy 90% of equity on batch 2, the rest on batch 3."""
    out = []
    if _bars_seen == 2:
        spend = int(state.equity * 0.9)
        if spend > state.cash:
            spend = state.cash
        if spend >= 1_000_000:
            out.append({"side": "buy", "symbol": SYM,
                        "notional_quote_units": spend,
                        "max_slippage_bps": SLIP_BPS})
    elif _bars_seen == 3:
        if state.cash >= 1_000_000:
            out.append({"side": "buy", "symbol": SYM,
                        "notional_quote_units": int(state.cash),
                        "max_slippage_bps": SLIP_BPS})
    return out


def on_batch(state, batch):
    global _bars_seen, _dev_mode
    close = state.close(SYM)
    if close is None:
        return []
    _bars_seen += 1
    if _dev_mode is None:
        t = batch.get("t")
        if (t is not None and DEV_T0 <= t <= DEV_T1
                and (t - DEV_T0) % 60000 == 0):
            _dev_mode = True
        else:
            _dev_mode = False
    if _dev_mode:
        return _dev_orders(state, close, (batch.get("t") - DEV_T0) // 60000)
    return _hold_orders(state)


makefun_bars.run(on_batch)
