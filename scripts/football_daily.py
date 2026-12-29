import argparse
from football_engine.service import run

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="竞彩官方赛事分析")
    parser.add_argument("--match-id", help="仅复算指定赛事 ID")
    args = parser.parse_args()
    print(f"本次分析 {run(args.match_id)} 场赛事")
