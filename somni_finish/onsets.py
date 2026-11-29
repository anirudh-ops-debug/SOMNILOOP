"""Export first decision time for each contiguous disturbance episode."""
import argparse,csv,json
from pathlib import Path
def main():
    p=argparse.ArgumentParser()
    p.add_argument("session",type=Path)
    args=p.parse_args()
    data=json.loads(args.session.read_text())
    path=args.session.with_name("candidate_onsets.csv")
    active=False
    count=0
    with path.open("w",newline="") as stream:
        w=csv.writer(stream);w.writerow(["onset_s"])
        for row in data["updates"]:
            states=[c["state"] for c in row["channels"]]
            flags=[s in ("disturbance","rem-like disturbance") for s in states]
            candidate=all(flags) if data["config"]["strict"] else any(flags) and all(s in ("stable","disturbance","rem-like disturbance") for s in states)
            if candidate and not active:
                w.writerow([row["time"]-data["start_second"]]);count+=1
            active=candidate
    print(count,"distinct candidate onsets in segment-relative seconds:",path)
if __name__=="__main__":main()
