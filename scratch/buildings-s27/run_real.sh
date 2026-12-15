#!/bin/sh
# The real-data tests of test_roofs / test_wings / test_outlines, called directly (skip marks ignored).
# usage: sh run_real.sh <checkout> > out.txt
C="$1"
S=/c/Users/jnutk/AppData/Local/Temp/claude/s/328368272640/scratchpad/buildings-s27
PY=/c/source/vuckfield-buildings/pipeline/.venv/Scripts/python
export VUCKFIELD_BLENDER='C:\nonexistent\blender.exe'
fail=0
for t in test_roofs:test_ridgewoods_shells_with_scaffold_on_their_decks_take_the_default_roof \
         test_roofs:test_ridgewoods_homes_standing_in_the_old_sawmills_sheds_take_the_default_roof \
         test_roofs:test_maltmead_cottage_is_read_where_it_stands_a_gable \
         test_roofs:test_region_1_has_no_flat_houses_with_sloped_lidar \
         test_roofs:test_no_house_the_lidar_cannot_see_stands_over_three_storeys_on_a_tag_alone \
         test_roofs:test_the_ringles_cross_estates_offset_roofs_are_sampled_where_they_stand \
         test_roofs:test_semis_share_their_gable_on_real_roofs \
         test_wings:test_wings_from_a_wall_draw_no_ledge \
         test_wings:test_the_highlands_gets_its_two_front_gables \
         test_wings:test_new_town_424502977_shows_its_hip \
         test_wings:test_region_1_complex_roofs_draw_each_wall_once_without_cracks \
         test_wings:test_a_clean_gable_off_its_outline_is_one_roof \
         test_wings:test_a_wall_box_drawing_a_ledge_is_refused_on_real_data; do
  m=${t%%:*}; f=${t#*:}
  if ! grep -q "def $f" "$C/pipeline/tests/$m.py"; then echo "NOT FOUND $m $f"; continue; fi
  if "$PY" -I "$S/run_one.py" "$C" "$m" "$f" > "$S/ro_$f.txt" 2>&1; then echo "PASS $f"; else echo "FAIL $f"; fail=1; tail -5 "$S/ro_$f.txt"; fi
done
exit $fail
