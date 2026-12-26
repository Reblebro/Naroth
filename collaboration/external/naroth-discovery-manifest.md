# Naroth discovery pack: text manifest

This is the manifest for naroth-discovery-pack.zip. The zip holds 117 text files (2,031,137 bytes of source). It has no holdout repo, no holdout test, no answer key and no secret.

## Brief

The prototype runs the configured tests before planning. It parses the first failing test, extracts a literal call example, and gives that to the planner. When the prompt names no function, the target comes from the traceback or assertion. Existing repair strategies then make a small edit.

The real CLI at `ee22cdb8` plans before it runs any test. With a plain prompt like `One test fails. Fix the code.` it has no target, so it returns `planner_failed` with no edit.

On 13 self-built fixtures with a plain prompt, the prototype fixed 10 and refused 3, with 0 wrong edits. On both all-pass fixtures it returned `no_defect` with no edit. On its own earlier 5 repos it scored 4/5 on two fresh runs. An independent review found no name cheat and one real risk: all fixtures are small and unittest-shaped.

## Pack and commits

- zip name: naroth-discovery-pack.zip
- zip size: 429264 bytes
- zip SHA-256: a3b8e4d8dbce6108a316eefd541a748e454a90e6ed07bd530c70096902c6c830
- real CLI baseline: ee22cdb813225f2d5ed9bba032f8f4f10f01a742
- prototype branch work/selfdev-champ: e3c8c7e8277d59e99d35d9f1ff88b0d30f3f7864
- audit and review files: 6e7eff6ee719a357deec9847820ad5364660694c

## Run command

```
unzip -q naroth-discovery-pack.zip -d naroth-discovery-pack
cd naroth-discovery-pack/e3c8c7e82
PYTHONPATH=naroth python3 -B collaboration/run_discovery_prototype.py
```

Expected: combined accepted 13 of 13, fixed 10, refused 3, failed 0; original 8 of 8, fixed 7, refused 1; new 5 of 5, fixed 3, refused 2; both no_defect rows status no_defect, empty diff, baseline passed.

## File tree with sizes and SHA-256

```
6e7eff6e/
  audit_holdouts/
    discovery_gap_ee22cdb8.json  72966  d26d64873d20bff338465e0a47fdc11ad73ee5c10e2884fb39f793fcc7725d3f
    discovery_gap_ee22cdb8.md  16549  1636455e012e41ab00753dbc88882975610c7ee3415aceaa79cd3ff1b9ffe8cf
    discovery_prototype_review.json  7886  4c2ccf46bcba2ae2799a54fd0e2e45fa6a1428fce97aa3a6baed622c61047660
    discovery_prototype_review.md  6811  26bbd57e0ede3eba2dc08f0280a09db32426efa20272290ec305d879eb8cbf82
PACK_NOTES.md  4445  02a8551903030a5d19fb3e56bcdfad5b41d5ca42462df51b0aec5f3dc819d612
RUN.md  1387  1d06e99de6226683ef572937a9fe179a3c9744172bf30f946f0272c1cd5a4389
e3c8c7e82/
  collaboration/
    discovery-copy-sheet.md  9555  c1aa57969fe1547b953caa9f359221cfa9e6e9d7386027d6dc2a5b954a36fccc
    discovery-prototype.md  7938  90a8f7a7c469810001c5fc1f12cf73b8c374e83b050f445f3c928355a70114da
    discovery_prototype_fixtures/
      access_level/
        .naroth.json  88  e6dfcc07a43283b6a7b9861d2b401d25e6271e84c02f7b0de22f8da3aacb1eea
        access/
          __init__.py  18  7351aed7ae35b63efc4b4252ed10b762e60d3f9d5a00c0cefb3e5a8f555e4c2d
          levels.py  63  ee63394dc663bd670d6fa5e245d2b850af2a14c96ae5ac6659a6f7a9e9d07bae
        tests/
          __init__.py  17  3053488a13b7ad50b47365ed5dfefafe19a9f3d23fbb0882218a2401eef35292
          test_levels.py  344  541d65c68716d33eb7f91f5ef5d282d50091a12b59676bdee58655c792911abb
      all_good/
        .naroth.json  88  e6dfcc07a43283b6a7b9861d2b401d25e6271e84c02f7b0de22f8da3aacb1eea
        mathutil/
          __init__.py  16  63b786ecd1e10a50e850f48c3ab59d0c46a8ca731532400147a3bb3458433afa
          ops.py  66  4d7c900f7f5af6180ff2a0c2e54cec11b6af92796b173f41820a5d2db61032e5
        tests/
          __init__.py  17  3053488a13b7ad50b47365ed5dfefafe19a9f3d23fbb0882218a2401eef35292
          test_ops.py  232  4036613c0c6b62d42c777965a0e63eaaa2fc7672a5de1f46b2da4cc117ba14cc
      all_good_pytest/
        .naroth.json  41  62950da9184134da6b44725a3c720e48e8a3d700677dc787e4debc8d0083de68
        mathutil/
          __init__.py  16  63b786ecd1e10a50e850f48c3ab59d0c46a8ca731532400147a3bb3458433afa
          ops.py  66  4d7c900f7f5af6180ff2a0c2e54cec11b6af92796b173f41820a5d2db61032e5
        run_tests.py  2412  37cb7d328c2f84cebfb150578830d57dc4fd2a53584f6811738f6be389c31ea6
        tests/
          test_add_style.py  131  d5490ce66811bb2f9072ddd6ebb41e7e05f11559f7c0f11dd9b40c849b521456
      duplicate_name/
        .naroth.json  88  e6dfcc07a43283b6a7b9861d2b401d25e6271e84c02f7b0de22f8da3aacb1eea
        pricing/
          __init__.py  19  86e01097b7e2aa876195bfd480dcd98075d2ca290240cab51de02b2e2618d2a6
          base.py  98  ab1008e87763eb7abba7e1770560c0559ea80bef92f3cf6ba1966420249dfa92
          promo.py  101  f0793d3240b5bbce73e7cd8c8250d1db28c8b28df48a9571bd185001b323cb06
        tests/
          __init__.py  17  3053488a13b7ad50b47365ed5dfefafe19a9f3d23fbb0882218a2401eef35292
          test_promo.py  366  a19cebec8a07e6af27fd44c0de04b05e433b054c31d5b0897c12c28aa27c86ff
      exception_expected/
        .naroth.json  88  e6dfcc07a43283b6a7b9861d2b401d25e6271e84c02f7b0de22f8da3aacb1eea
        tests/
          __init__.py  17  3053488a13b7ad50b47365ed5dfefafe19a9f3d23fbb0882218a2401eef35292
          test_checks.py  312  a1f83b90f83781438d95d4ce83e6912c98ab755c5d17d3e6cdc3595cb81ffb7a
        validation/
          __init__.py  22  1044c9d3d65ac18408b8576e0d3cbf59a5b4ea38771a3af927faec9518779bd0
          checks.py  68  973aaaee07e5c8672af13c4f1b9f229d64776f0c5823b205712aa7f1f5f37c22
      helper_assert/
        .naroth.json  88  e6dfcc07a43283b6a7b9861d2b401d25e6271e84c02f7b0de22f8da3aacb1eea
        shop/
          __init__.py  16  2d408cae6598b568fa520c5b5560dd55111723591eb4cf4a508043571459fe81
          pricing.py  84  1b82b08b55e9e3b376863e6c3951e661d06a1d7afd0c4a767ac4472ac4c531b0
        tests/
          __init__.py  17  3053488a13b7ad50b47365ed5dfefafe19a9f3d23fbb0882218a2401eef35292
          test_pricing.py  379  59d2acecce99c86e37679a0b2f36c84afffd6bb337c45e679678499579dc35e7
      helper_share/
        .naroth.json  88  e6dfcc07a43283b6a7b9861d2b401d25e6271e84c02f7b0de22f8da3aacb1eea
        billing/
          __init__.py  19  77e68b9aca3405ea68a08e829aacbaf359177905f934f1a0fbb6ab0f1dc8b4ba
          fees.py  220  1068e480c6a1102ae77c4eb11d22d9877d4ac0e9e3a13b9662031c3f6be74309
        tests/
          __init__.py  17  3053488a13b7ad50b47365ed5dfefafe19a9f3d23fbb0882218a2401eef35292
          test_fees.py  401  986931463a2abc134a083b4b98c752570dc90101c7b37cfa9ffee21cab2d78d9
      indirect_total/
        .naroth.json  88  e6dfcc07a43283b6a7b9861d2b401d25e6271e84c02f7b0de22f8da3aacb1eea
        sales/
          __init__.py  17  df78635dd6cf8cc73c7919022da5b660e372a50d4e9a0a8c29a37ba50c088e52
          prices.py  102  42a56fa4998c656229ae9a736e4a9e57535357cff63c5f445fb2540dd1e13eee
        tests/
          __init__.py  17  3053488a13b7ad50b47365ed5dfefafe19a9f3d23fbb0882218a2401eef35292
          test_prices.py  338  24e2dd7d7835f781ca2aeef9877bec0fc1ab5e44aa6ffb33235bc623b84a6cbc
      nonliteral_oracle/
        .naroth.json  88  e6dfcc07a43283b6a7b9861d2b401d25e6271e84c02f7b0de22f8da3aacb1eea
        calc/
          __init__.py  16  da4223970f1bf09c6eba5d9e8095f9b793c82261b8943e5f4be23e5806ededfe
          prices.py  97  be70bce57189b26abe49e15161e876cfa2164a9ea17b2325a459bc5ea08e4b4e
        tests/
          __init__.py  17  3053488a13b7ad50b47365ed5dfefafe19a9f3d23fbb0882218a2401eef35292
          test_prices.py  351  8025db98b667e63118e8558abddea11d088708587ac9ed3b14a7bc266e733e25
      page_order/
        .naroth.json  88  e6dfcc07a43283b6a7b9861d2b401d25e6271e84c02f7b0de22f8da3aacb1eea
        paging/
          __init__.py  18  79672746f53df7d9f425c75b57470bbcb9af7bf928cb58de96d7ff454f1d095c
          pages.py  81  fa8f32502af4ce99361634f5846502fff8c2eeb70e49e75c01c6b619ad9eb3fe
        tests/
          __init__.py  17  3053488a13b7ad50b47365ed5dfefafe19a9f3d23fbb0882218a2401eef35292
          test_pages.py  406  9a88b5a8a5ebd1799d62d2de05486f1b1e11e575f774ab38547d5f6b7257020d
      pytest_total/
        .naroth.json  41  62950da9184134da6b44725a3c720e48e8a3d700677dc787e4debc8d0083de68
        run_tests.py  2412  37cb7d328c2f84cebfb150578830d57dc4fd2a53584f6811738f6be389c31ea6
        shop/
          __init__.py  16  2d408cae6598b568fa520c5b5560dd55111723591eb4cf4a508043571459fe81
          cart.py  96  a7398bc38415f38dbc5464bdbb6b38b2beff39b802efb5223849884e13ac5cf2
        tests/
          test_cart_style.py  239  fedabeb891e62a4ce6804d40afa8f9ebf532062589d1a7aa241ca75f2e854570
      sale_price/
        .naroth.json  88  e6dfcc07a43283b6a7b9861d2b401d25e6271e84c02f7b0de22f8da3aacb1eea
        pricing/
          __init__.py  19  86e01097b7e2aa876195bfd480dcd98075d2ca290240cab51de02b2e2618d2a6
          discount.py  112  a2ccdf4057ecdd6e3e07a67268562678f89112d16dd108308c2df0404d06239f
        tests/
          __init__.py  17  3053488a13b7ad50b47365ed5dfefafe19a9f3d23fbb0882218a2401eef35292
          test_discount.py  385  477a96e7f6dec140335c1fa54e54682227d8c31b067ab062f196eddfb1013c87
      scores_average/
        .naroth.json  88  e6dfcc07a43283b6a7b9861d2b401d25e6271e84c02f7b0de22f8da3aacb1eea
        grades/
          __init__.py  18  0b9e14157557a60c497fdf4022bd48b60ff948c2f278fbf584da53ef6413ccfe
          stats.py  108  f087f4f7e942bfb8c051ff859649ed99830a4455f145d2e22973b629c551c906
        tests/
          __init__.py  17  3053488a13b7ad50b47365ed5dfefafe19a9f3d23fbb0882218a2401eef35292
          test_stats.py  387  056d2690dab8c391dfb17e657f83b5213d16c8b2f3a05f8ac696404f7c500a8a
      shop_total/
        .naroth.json  88  e6dfcc07a43283b6a7b9861d2b401d25e6271e84c02f7b0de22f8da3aacb1eea
        shop/
          __init__.py  16  2d408cae6598b568fa520c5b5560dd55111723591eb4cf4a508043571459fe81
          cart.py  96  a7398bc38415f38dbc5464bdbb6b38b2beff39b802efb5223849884e13ac5cf2
        tests/
          __init__.py  17  3053488a13b7ad50b47365ed5dfefafe19a9f3d23fbb0882218a2401eef35292
          test_cart.py  375  e90176bf94b160db18f8fc7d15ba02cd0fcef91bc3b4093650b5481b797ebb69
      unexpected_exception/
        .naroth.json  88  e6dfcc07a43283b6a7b9861d2b401d25e6271e84c02f7b0de22f8da3aacb1eea
        shop/
          __init__.py  16  2d408cae6598b568fa520c5b5560dd55111723591eb4cf4a508043571459fe81
          items.py  73  90ace0c355ddf8b876e5f359cbdde354c6032bc6cf7441f80d98358f08b56221
        tests/
          __init__.py  17  3053488a13b7ad50b47365ed5dfefafe19a9f3d23fbb0882218a2401eef35292
          test_items.py  301  3c181f748c019ca7e174759794023ab9aeb09bd05dfa9eeb0c86a04952efd2da
    run_discovery_prototype.py  3906  193a73b613a2f0b2311207f2758b32608ff93f9a255f42bd62b22a4e036f3bec
  naroth/
    code_gate69.py  8593  cc7be19cacdc4af0c3a25ba19bc9659d7337f87461531511d16d5803a210461a
    naroth_cli/
      __init__.py  316  3a95cb106f42896cbb7afa78ea305e5ff18cc78fcf60f09c5e9723abb3baf7f6
      __main__.py  13248  e90b1a71ee417d3458001cfdf76cccaa7fe3cabb8694603e8c13f0903c198ed7
      chat.py  12385  3c02d16a279e88de3a9b1a147ff54fa43fc5223da4caad5ea922550f7b25392e
      config.py  7588  8ad5fc534367d76d9d4250340350ab20f925989bd1afe44dce8c0fb3993eaa3b
      core.py  40721  8050b752e671b3803f8be397603a41cc9a85fd99d58166c28d513a025f6e712a
      dict_key_missing.py  77992  3a3f179c7d34b4a2006682b26a6a1088e9c604484917877c940057b2746c1b97
      discovery_prototype.py  27957  536b3bb3338e32ce41fd2fa6a0cc4381f06e2a84046eef9a12f66e030042a8f9
      full_access.py  9988  41e185830e29d45b28cdffe0bb91a565916f72523422fed5ac3305a8012ed3dd
      levels.py  3475  dbc590a598449117bd082754f262cb6e46b03ccd5b82a73983b580fbcc52a714
      missing_return_repair.py  62188  2f8339ec0cd9f9ca4c4c73746c5d04dd42debb6559e5217c9be106dfadb3da63
      mutable_default_argument.py  62600  154252e6ef600fd42dea10c208b81bb2f88dd3def917f5d9eab9eb64da4f8850
      native_planner.py  618865  9bc6ea7bfffb1b53117d8c44b83f3333e74e3abd4bd8b6ba5842a7f2d62f8a87
      negative_index_slice.py  48576  e646ef80a636f29e104c64a4bb505647118d63662c9982c2270af4db7e2d6516
      off_by_one.py  63149  b66d7c3d1085523f2d3f6c7b94b98905c64a3829285c6e7719b42b45d45f2221
      probe_skips.py  1801  e05026f1e99c1329a396acb3780fdefab574260defc35c9e182c0a3783f42219
      repo.py  11336  44b19426913de09685c56fb42280fc64a1fdbdc08ef85054f7941afab010e4d8
      runner.py  21301  b3c33a31a76782a6ea10098648361fbc1ed572d6e1cb62dd2ebf81bee67557ef
      selfdev.py  38200  659578e8626053a18f70f19de115573f177420d98b4a7a9f59d79ea7964c5c1a
      selftest.py  9993  ee9b6a7d133e01a75dd3af20976cc08cb2492f839e34a2dea18905ef73c56725
      string_prefix_suffix.py  66004  bc04ac11bd092631010fda2ec31695a6ac6d484e8e63bb2a6a556313a5e5d2e4
      theme.py  27460  57f65ca9c943c5faf60b65aecfd04505246b9b74a3b65d8e6123697a9c59e029
      voice.py  6347  adb454807cabb618002bc4f0d6a5f17793e7c20188e1a8d161065bfaaf6ec440
    project_structure.py  5468  ab9b068cdabefee8612317e5cfdd275f9096c29ac5bef393219cdb49d81bdf71
    synthesis65.py  6986  271c19bf6a726a1aed8c671948ddf24155cd6a4bfa05924aaeea64c7473fafec
ee22cdb8/
  bin/
    naroth  261  cf268ef3d5b0302acb4ee13a96418173db0d4035a1e0753c4f0eee9d68f32a17
  naroth/
    naroth_cli/
      core.py  71540  f9fac5dbe1767bfb5b3c74419e146d68f0d275813aa1c11f5d4f16743f127eaf
      gap_discovery.py  71815  5dbd61f21bb1f0ba38d43f883625210a53599e5d0073702a424167a5ddd9d9c5
      native_planner.py  303442  eca7c6d0093a2df5c6c62d74ff4075cfc78b389dc227211a6f3590a8146ca510
      repo.py  10939  ae75bd01a2e3d1fe768147925a481cc6feec281f6acdd4da7c0b0dbab7bdcb09
      repo_answers.py  91578  0e0189042c17fd9d63ac68f98aa973174803c8062e8205c10ffbd9d7d8b59cd1
      runner.py  73781  4dff69c72956ddfdec10ddf0524e752a0a5c1d11bf4e6f7ea8282c7a4da7ae8a
```

## Priority order for reading

1. PACK_NOTES.md
2. RUN.md
3. 6e7eff6e/audit_holdouts/discovery_gap_ee22cdb8.md
4. e3c8c7e82/collaboration/discovery-prototype.md
5. 6e7eff6e/audit_holdouts/discovery_prototype_review.md
6. e3c8c7e82/collaboration/discovery-copy-sheet.md
7. e3c8c7e82/naroth/naroth_cli/discovery_prototype.py
8. e3c8c7e82/naroth/naroth_cli/native_planner.py (only the changed parts)
9. ee22cdb8/naroth/naroth_cli/core.py
10. the fixture repos under e3c8c7e82/collaboration/discovery_prototype_fixtures/

For each requested file, output starts with a line `=== path ===` and then the full file in a code block.
