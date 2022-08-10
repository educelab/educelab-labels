import uuid
import argparse
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', '-o', type=str, help="Output file path")
    parser.add_argument('--domain', type=str, default='edu.uky',
                        help='Domain string in inverse format '
                             '(e.g. com.google)')
    parser.add_argument('--entity', type=str, default='educelab')
    parser.add_argument('--project', type=str, required=True)
    parser.add_argument('--start-index', type=int, default=1)
    parser.add_argument('--end-index', type=int, default=10)
    parser.add_argument('--padding', type=int, default=5)
    args = parser.parse_args()

    # Setup output file path
    if args.output is None:
        args.output = 'uuid.csv'

    # Setup base uuid's
    domain = uuid.uuid5(uuid.NAMESPACE_DNS, args.domain)
    entity = uuid.uuid5(domain, args.entity)
    project = uuid.uuid5(entity, args.project)

    # Setup indexing
    start = args.start_index
    end = args.end_index + 1

    # Open file
    with Path(args.output).open('w') as f:
        f.write('epc,qr,readable-l1,readable-l2\n')
        # Write rows
        for i in range(start, end):
            idx = f'{i:0{args.padding}}'
            uuid_obj = uuid.uuid5(project, idx)
            epc_data = qr_data = uuid_obj.hex.upper()
            l1 = '.'.join([args.domain, args.entity, args.project, idx])
            l2 = str(uuid_obj)
            f.write(f'{epc_data},{qr_data},{l1},{l2}\n')


if __name__ == '__main__':
    main()
