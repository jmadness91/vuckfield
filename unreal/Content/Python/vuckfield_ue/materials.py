"""What the materials built here in Python share (M_Water, M_Foliage, M_Car, an experiment's): emptying the saved
asset before it is built again (#175). Pure Python, handed the editor's MaterialEditingLibrary, so a test can run it.

UE 5.8's `delete_all_material_expressions` deletes from the material's expression list while a range-for walks it
(MaterialEditingLibrary.cpp; TArray::RemoveAll compacts the list in place and the loop's end stays where it was), so
one call deletes the first node, skips the one moved into its slot, and so on: of n nodes, (n - 1) // 2 are left.
A rebuild then kept the last build's nodes beside its own: on the -Full of 7fada0e a saved M_Water held two Single
Layer Water outputs and did not compile (budletts' "water on M_Water" step), and M_Foliage has carried 2 old nodes,
unlinked, since its first rebuild (M_Car's 2 nodes go in one call). clear() calls it until none is left.
"""


def clear(mat, mel):
    """Every expression of mat deleted, through mel (unreal.MaterialEditingLibrary). Each call deletes about half,
    so this repeats it while the count falls; raises if a call deletes none (the engine would not delete them).
    Returns how many calls it took."""
    left = mel.get_num_material_expressions(mat)
    calls = 0
    while left:
        mel.delete_all_material_expressions(mat)
        calls += 1
        now = mel.get_num_material_expressions(mat)
        if now >= left:
            raise RuntimeError(f"{mat.get_name()}: {now} material expressions left that will not delete")
        left = now
    return calls
