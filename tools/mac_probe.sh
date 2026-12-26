set -x
cd $(mktemp -d); b=$1; mkdir keep copy; for q in keep copy; do printf x > $q/s; python3 -c "import os,sys; os.truncate('$q/s', 10<<20)"; done; stat -f '%b %z %N' */s; $b delete --apply --json copy --keep keep; $b undo --json; stat -f '%b %z %N' */s; cmp keep/s copy/s && echo HOLES SAME
