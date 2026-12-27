#!/bin/sh
# run.sh <RadioStuff> <radio-subs' data folder> <LeonidaPedia's "TV, films and video"> <its "Ambient lines">
#        <clips.txt> <clips.bin> <police-radio.txt> <police-radio.bin>
#
# Rebuilds everything in data/ from the projects named in credit.txt. The last four come from your own game:
#   python3 tools/list_clips.py <RadioStuff>/RadioSubs/GameSub <"Ambient lines"> clips.txt police-radio.txt
# and then, for each of the two lists:
#   powershell -ExecutionPolicy Bypass -File tools\read_clips.ps1 -Game <its folder> -List clips.txt -Out clips.bin
set -eu
here=$(dirname "$0")
subs="$1/RadioSubs/GameSub"
python3 "$here/build_data.py" "$subs" "$2" "$5" "$6" "$here/../data"
python3 "$here/build_tv.py" "$3" "$subs/radio" "$here/../data"
python3 "$here/build_street.py" "$subs" "$4" "$5" "$6" "$here/../data"
python3 "$here/build_police.py" "$subs" "$7" "$8" "$here/../data"
