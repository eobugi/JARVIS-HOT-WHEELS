"""Reviewed offline groups, expected counts fixed before execution."""
GROUPS = {'recognition105': ('test_v105_distorted', 6), 'recognition106': ('test_v106_fusion', 6), 'cards107': ('test_v107_cards', 5), 'inventory108': ('test_v108_visual_inventory', 6), 'variant109': ('test_v109_variant_gate', 8), 'recognition110': ('test_v110_114', 32), 'ocr115': ('test_v115_119', 38), 'auction120': ('test_v120_124', 49), 'catalog165': ('test_v165_169', 26), 'catalog170': ('test_v170_174', 25), 'desk175': ('test_v175_179', 27), 'recovery205': ('test_v205_209', 35), 'setup210': ('test_v210_214', 30), 'alarm215': ('test_v215_219', 33), 'ebay220': ('test_v220_224', 36), 'smoke225': ('test_v225_229', 25), 'smoke230': ('test_v230_234', 25), 'report235': ('test_v235_239', 35), 'data250': ('test_v250_254', 27), 'baseline101': ('test_v101', 22), 'macfix102': ('test_v102_macfix', 5), 'ranking103': ('test_v103_ranking_guard', 9), 'tiles104': ('test_v104_dense_tiles', 6)}
def validate_groups(groups):
    modules=set()
    for key, (module,count) in groups.items():
        if not key.isascii() or not key.isalnum() or not module.startswith('test_') or not module.isidentifier() or type(count) is not int or count < 1 or module in modules:
            raise ValueError('invalid regression inventory')
        modules.add(module)
    return dict(groups)
