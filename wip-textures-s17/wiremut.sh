#!/bin/sh
# #159 wiring mutants: each breaks build.py's bare set in a copy (pvm) of pv's pipeline, builds nursery-lane there
# (cars and front steps) and runs the built grass test, which must fail. Then the unbroken copy must pass.
#   sh wiremut.sh
S="C:/Users/jnutk/AppData/Local/Temp/claude/e5e76f4691bb8aea/e2f3177e-4d84-411f-a96f-b7a40b7752b3/scratchpad/textures-s17"
W=/c/source/vuckfield-textures
PY="$W/pipeline/.venv/Scripts/python"
PV="$S/pv"
M="$S/pvm"
REGION=${REGION:-nursery-lane}
run() {  # name old new
  name=$1; old=$2; new=$3
  if [ -e "$M/data/cache" ]; then MSYS_NO_PATHCONV=1 cmd /c rmdir "$(cygpath -w "$M/data/cache")" || exit 1; fi
  rm -rf "$M/pipeline" "$M/regions" "$M/world.json" "$M/build/regions/$REGION" || exit 1
  mkdir -p "$M/data" "$M/build/regions" || exit 1
  cp -r "$PV/pipeline" "$PV/regions" "$PV/world.json" "$M/" || exit 1
  rm -rf "$M/pipeline/.pytest_cache"
  for d in "$PV"/build/regions/*/; do
    r=$(basename "$d"); mkdir -p "$M/build/regions/$r" && cp "$d/alignment.json" "$M/build/regions/$r/" || exit 1
  done
  [ -d "$M/build/textures" ] || cp -r "$PV/build/textures" "$M/build/textures" || exit 1
  MSYS_NO_PATHCONV=1 cmd /c mklink /J "$(cygpath -w "$M/data/cache")" "C:\\source\\vuckfield\\data\\cache" > /dev/null || exit 1
  if [ -n "$old" ]; then "$PY" -I "$S/replace.py" "$M/pipeline/vuckfield/build.py" "$old" "$new" || exit 1; fi
  cd "$M/pipeline" || exit 1
  PYTHONPATH="$M/pipeline" "$PY" "$S/whichvf.py" "$M/pipeline" > /dev/null || exit 1
  PYTHONPATH="$M/pipeline" VUCKFIELD_BLENDER='C:\nonexistent\blender.exe' "$PY" -m vuckfield build "$REGION" > "$S/wiremut-build.log" 2>&1 || { echo "$name: BUILD FAILED"; return; }
  if PYTHONPATH="$M/pipeline" VUCKFIELD_TEST_BUILD=0 VUCKFIELD_BLENDER='C:\nonexistent\blender.exe' "$PY" -m pytest -q -p no:cacheprovider tests/test_ground.py -k "built_terrain_grows and $REGION" > "$S/wiremut-$name.log" 2>&1; then
    echo "$name: test PASSED"
  else
    echo "$name: test FAILED ($(grep -c ' skipped' "$S/wiremut-$name.log") skip lines)"; grep -E "^E " "$S/wiremut-$name.log" | head -2 | cut -c1-300
  fi
}
run W1_no_steps "    flights = [f for _, f in doors.values() if f is not None]" "    flights = []"
run W2_no_cars " + flights + [c.footprint() for c in car_list])" " + flights)"
run W3_no_houses "street_plan.paved_near, house_area, water_and_decks," "street_plan.paved_near, water_and_decks,"
run W4_no_streets "bare = shapely.union_all([g for g in (street_plan.roads_near, street_plan.paved_near, house_area," "bare = shapely.union_all([g for g in (house_area,"
run W0_unbroken "" ""
echo "wiremut done"
