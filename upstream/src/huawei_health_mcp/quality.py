"""No location data is emitted. Times are elapsed unless explicitly labelled."""
from datetime import timedelta, timezone
from math import isfinite
from .analysis import SPEED_TYPE

HR = "com.huawei.instantaneous.exercise_heart_rate"
CUMULATIVE = "com.huawei.continuous.distance.total"


def number(v):
    return type(v) in (int, float) and isfinite(v) and v >= 0


def native_segments(raw):
    """Conservative allowlist. Field names with no explicit units are never guessed."""
    summary = raw.get("activitySummary")
    if not isinstance(summary, dict):
        return []
    pace = summary.get("paceSummary")
    for block in [summary, pace] if isinstance(pace, dict) else [summary]:
        for key in ("splits", "paceMap", "laps"):
            seq = block.get(key)
            if not isinstance(seq, list) or not seq or len(seq) > 2000:
                continue
            out = []
            for row in seq:
                if not isinstance(row, dict):
                    break
                m, s = row.get("distanceMeters"), row.get("durationSeconds")
                if not number(m) or m <= 0 or not number(s) or s <= 0:
                    break
                out.append((m, s))
            else:
                return out
    return []


def series(detail, datatype, field):
    candidates = []
    for group in detail.details:
        points = {}
        for p in group.sample_points:
            v = p.values.get(field)
            if p.data_type_name == datatype and number(v):
                points[p.timestamp] = v
        if points:
            candidates.append(sorted(points.items()))
    return max(candidates, key=len, default=[])


def gap(points):
    return max(((b[0]-a[0]).total_seconds() for a,b in zip(points,points[1:])), default=None)


def inspect(record, detail, utc_offset_min=480, reference_m=None):
    if not -720 <= utc_offset_min <= 840:
        raise ValueError("utc_offset_min outside range")
    if reference_m is not None and (not number(reference_m) or not reference_m):
        raise ValueError("reference_m must be positive")
    start, end = record.start_time or detail.start_time, record.end_time or detail.end_time
    elapsed = (end-start).total_seconds() if start and end else None
    ms = record.active_time_ms if record.active_time_ms is not None else detail.active_time
    active = ms/1000 if number(ms) else None
    delta = elapsed-active if elapsed is not None and active is not None else None
    hr = series(detail, HR, "bpm")
    speed = series(detail, SPEED_TYPE, "speed")
    tz = timezone(timedelta(minutes=utc_offset_min))
    return dict(activity_id=record.activity_id, activity_type=record.activity_type,
                start_utc=start.astimezone(timezone.utc).isoformat() if start else None,
                start_local=start.astimezone(tz).isoformat() if start else None,
                utc_offset_min=utc_offset_min, device_timezone=detail.time_zone,
                elapsed_s=elapsed, active_s=active, elapsed_minus_active_s=delta,
                distance_m=record.distance, avg_pace_s_km=record.avg_pace,
                distance_difference_pct=round((record.distance/reference_m-1)*100,3) if reference_m and record.distance else None,
                native_segments=len(record.native_segments), hr_samples=len(hr), max_hr_gap_s=gap(hr),
                speed_samples=len(speed), max_speed_gap_s=gap(speed),
                first_speed_offset_s=(speed[0][0]-start).total_seconds() if speed and start else None,
                last_speed_offset_s=(end-speed[-1][0]).total_seconds() if speed and end else None,
                warning="时差不等于自动暂停。负值须复核单位。距离差不能证明 GPS 误差。设备类型以用户核实为准。")


def splits(record, detail, step_m=1000):
    if not 100 <= step_m <= 50000:
        raise ValueError("step_m 100–50000")
    total = record.distance
    notes = []
    def fail(reason):
        return dict(source="unavailable", reason=reason, notes=notes, splits=[])
    def emit(rows, source, measured):
        return dict(source=source, step_m=step_m, measured_m=round(measured,2),
                    device_m=total, difference_m=round(measured-total,2) if total else None,
                    notes=notes, splits=rows)
    def row(m,t,prev_m,prev_t):
        return dict(at_m=round(m,2), elapsed_s=round(t,2), segment_s=round(t-prev_t,2),
                    pace_s_km=round(1000*(t-prev_t)/(m-prev_m),2))
    native=record.native_segments
    if native:
        m=t=0
        rows=[]
        for i,(dm,dt) in enumerate(native):
            if not (0 < dm <= step_m+0.1) or (i<len(native)-1 and abs(dm-step_m)>0.1):
                break
            rows.append(row(m+dm,t+dt,m,t))
            m,t=m+dm,t+dt
        else:
            if total and abs(m-total)<=max(5,total*.01):
                notes.append("仅在原始分段明确提供米、秒且总距离吻合时采用，时长沿用设备定义。")
                return emit(rows,"device_explicit_units",m)
        notes.append("原始分段与目标距离不匹配")
    info=inspect(record,detail)
    if info["elapsed_minus_active_s"] is not None and abs(info["elapsed_minus_active_s"])>5:
        return fail("起止时长和运动时长差超过5秒，缺少暂停区间，拒绝跨暂停积分")
    if not total or total<=0:
        return fail("缺少设备总距离，不能校验重建")
    for typ,key,source in [(CUMULATIVE,"distance","cumulative_interpolated"),(SPEED_TYPE,"speed","speed_integrated")]:
        p=series(detail,typ,key)
        if len(p)<2: continue
        if gap(p)>10:
            notes.append(source+" 存在大于10秒的采样空档")
            continue
        start=record.start_time or detail.start_time
        end=record.end_time or detail.end_time
        if not start or not end or abs((p[0][0]-start).total_seconds())>5 or abs((end-p[-1][0]).total_seconds())>5:
            notes.append(source+" 首尾覆盖不完整")
            continue
        cumulative=typ==CUMULATIVE
        if cumulative and p[0][1]>5: continue
        if not cumulative and any(v>15 for _,v in p): continue
        curve=[(0.,0.)]
        for (ta,a),(tb,b) in zip(p,p[1:]):
            dt=(tb-ta).total_seconds()
            dm=b-a if cumulative else (a+b)*dt/2
            if dm<0 or dm>15*dt: break
            curve.append((curve[-1][0]+dm,curve[-1][1]+dt))
        else:
            measured,t=curve[-1]
            if measured<=0 or abs(measured-total)>max(5,total*.03) or measured/step_m>2000:
                notes.append(source+" 距离偏差超限或分段过多")
                continue
            rows=[]; last_m=last_t=0; target=step_m
            for (ma,ta),(mb,tb) in zip(curve,curve[1:]):
                while target<=mb and target<measured-0.01:
                    at=ta+(tb-ta)*(target-ma)/(mb-ma)
                    rows.append(row(target,at,last_m,last_t))
                    last_m,last_t=target,at
                    target+=step_m
            rows.append(row(measured,t,last_m,last_t))
            notes.append("首个样本为零点；累计距离线性插值或速度梯形积分，未强制配平，末段可能不足整段。")
            return emit(rows,source,measured)
    return fail("无可验证的原生分段或连续轨迹，请提供设备分段截图")
