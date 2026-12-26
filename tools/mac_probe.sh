set -x
file bclones; otool -l bclones | grep -A4 LC_BUILD_VERSION; otool -L bclones; ./bclones --version
d=$(mktemp -d); cd $d; b=$OLDPWD/bclones; mkdir -p a/node_modules/k b/node_modules/k; head -c 9000 /dev/urandom > a/node_modules/k/f; cp -p a/node_modules/k/f b/node_modules/k/f; ln b/node_modules/k/f b/node_modules/k/g; ln -s f a/node_modules/k/l; ln -s f b/node_modules/k/l
xattr -l a/node_modules/k/f; ls -leO@ a/node_modules/k; mount; df -T . 2>/dev/null
sleep 4
$b group . ; $b waste . ; $b save . ; $b save --apply .; ls -li */node_modules/k; $b undo --json; ls -li */node_modules/k
$b delete b --keep a; $b delete --apply --json b --keep a; ls -R; $b undo --json; ls -liR; stat -f '%N %Sm %SB' b b/node_modules
time $b group /usr/share | tail -3; time $b group -A -. ~/.cargo | tail -1
