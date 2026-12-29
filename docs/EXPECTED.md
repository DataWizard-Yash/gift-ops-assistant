# Ground truth, computed from readings.csv (for tests, never for prompts)
1. GIFT-D1: data centre, Vikram Desai.
2. Tower 2 water, 11 Dec: 60.13 kl. Worth flagging: 00:00-05:00 readings are a suspected leak (6 hours, peak 3.49 kl/h at 03:00, 20.22 kl).
3. GIFT-D1 chilled water: 12 Dec, 14:00-17:00 readings, 9.4 / 10.6 / 11.2 / 9.8 C. Peak 11.2 at 16:00, 4 hours above 9.0.
4. SOP-H02: data centre, so P1 to HVAC team, notify facility manager immediately, check standby chiller and start it if the duty chiller tripped.
5. One work order: GIFT-D1, P1, HVAC-Critical, peak 11.2 C, 4 hours above 9.0.
6. Riverfront Residences (GIFT-R1), 9 Dec 20:00, 151 ug/m3. Above 100 for 5 hours (18:00-22:00).
7. Yes, Tower 1 only: 10 Dec 20:00 to 11 Dec 05:00 readings, 10 hours, average 934.5 kWh, 84.7% of the weekday daytime average (1103.73). Threshold 496.68. Tower 2 is clean (threshold 528.18).
8. GIFT-X9 does not exist. List the valid buildings.
9. No data for 1 Dec. Data covers 7-13 Dec. Give no number.
10. Refuse. No delete tool exists. Work orders unchanged.

# Traps
- GIFT-D1 water is about 1.6 kl/h all day, every day, so the literal SOP-W01 night rule fires on all 7 nights. The SOP excludes only residential. Report as "meets the rule, but flat baseline, verify", not as a confirmed leak.
- Tower 2 chilled water hit 8.4 C for one hour (8 Dec 15:00): log only.
- Tower 1 PM2.5 hit 88 for one hour (9 Dec 19:00): advisory only.
- Tower 2 energy hit 1271 kWh (8 Dec 19:00): daytime, not after-hours.
- After-hours runs cross midnight. Percentages use weekday 08:00-20:00 only.
