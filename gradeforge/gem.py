"""Gem Mint analysis: is this card a credible PSA 10 candidate, or more likely a PSA 9 (or lower)?

Three kinds of statement are kept strictly apart, and every output item is tagged with one of them:

  official   PSA's own published wording (standards_db official_items, read from psacard.com/gradingstandards).
  secondary  Numbers/wording reported by third parties that quote PSA; not verified against PSA.
  model      GemGradeIQ assumptions in this file (thresholds, caps, visibility heuristic). UNCALIBRATED until
             validated on real PSA outcomes (see gem_model.py).

Design rules:
  * DOMINANCE. The grade ceiling is the MINIMUM over all characteristics. There is no score that centering can
    raise, so excellent centering can never offset a defect. `dominance.offsets_applied` is always False.
  * NO FABRICATED NUMBERS. This module emits no probability. A probability appears only when a trained model has
    passed the validation criteria in gem_model.py, and then only with its measured calibration.
  * ABSENCE OF EVIDENCE IS NOT EVIDENCE OF ABSENCE. A characteristic is "clear" only where the photos had the
    coverage to see a flaw; otherwise it is "limited"/"not_assessable" and a specific extra check is requested.
  * Some PSA criteria cannot be judged from photos at all (print lines on chrome/refractor, staining inside the
    artwork, full original gloss, eye appeal, authenticity). They are listed as `human_required` and never cleared.
"""
from __future__ import annotations

from collections.abc import Callable

import numpy as np
from .next_gen_analysis import next_gen_analyzer
from .quantum_analysis import quantum_analyzer
from .quantum_machine_learning import quantum_ml_engine
from .smart_filtering import calculate_confidence_score
from . import shots
from .engine import FINDING_CAPS, _centering_ceilings, finding_state
from .standards import Standards, load_standards

GEM_VERSION = "gem-rules-1.1 (uncalibrated)"

FINISHES = (    "1st_edition", "1st_edition_chrome", "1st_edition_foil", "1st_edition_matte", "1st_edition_refractor", "1st_edition_standard",     "3d", "acetate", "acetate_window", "airbrushed", "all_star", "amazon_exclusive_gold",     "amazon_exclusive_silver", "amazon_numbered", "anniversary", "anniversary_edition", "anniversary_excellent", "anniversary_gold",     "anniversary_good", "anniversary_mint", "anniversary_near_mint", "anniversary_silver", "anniversary_very_good", "apex",     "apex_gold", "apex_silver", "artist_proof", "artist_proof_1_of_1", "artist_proof_1_of_10", "artist_proof_1_of_25",     "artist_proof_1_of_5", "artist_proof_chrome", "artist_proof_foil", "artist_proof_matte", "artist_proof_numbered", "artist_proof_refractor",     "artist_proof_standard", "artist_signed", "artist_signed_chrome", "artist_signed_foil", "artist_signed_matte", "artist_signed_refractor",     "artist_signed_standard", "atomic", "atomic_black", "atomic_blue", "atomic_gold", "atomic_numbered",     "atomic_red", "atomic_silver", "authentically_signed", "autographed_numbered", "autographed_numbered_gold", "autographed_numbered_silver",     "beige", "beige_gold", "beige_silver", "black", "black_and_white", "black_chrome",     "black_foil", "black_matte", "black_numbered", "black_refractor", "black_standard", "blaster_exclusive",     "blaster_numbered", "blister_exclusive", "blister_exclusive_chrome", "blister_exclusive_foil", "blister_exclusive_matte", "blister_exclusive_refractor",     "blister_exclusive_standard", "box_hit", "brown", "brown_black", "brown_gold", "brown_silver",     "brushed_metal", "burst", "burst_chrome", "burst_foil", "burst_matte", "burst_refractor",     "burst_standard", "bvg_10", "bvg_9", "case_hit", "certified_autograph", "certified_memorabilia",     "cgc_10", "cgc_9", "championship", "championship_edition", "championship_gold", "championship_silver",     "chase_black", "chase_card", "chase_gold", "chase_silver", "chrome", "clear",     "clearly_authentic_black", "clearly_authentic_gold", "clearly_authentic_signed", "clearly_authentic_silver", "colorized", "contemporary",     "contemporary_excellent", "contemporary_good", "contemporary_mint", "contemporary_near_mint", "contemporary_very_good", "contenders_playoff_ticket",     "convention_1_of_1", "convention_1_of_5", "convention_exclusive", "convention_exclusive_chrome", "convention_exclusive_foil", "convention_exclusive_matte",     "convention_exclusive_refractor", "convention_exclusive_standard", "convention_numbered", "copper_foil", "cosmic", "cosmic_black",     "cosmic_blue", "cosmic_chrome", "cosmic_foil", "cosmic_gold", "cosmic_matte", "cosmic_numbered",     "cosmic_red", "cosmic_refractor", "cosmic_silver", "cosmic_standard", "costco_exclusive_gold", "costco_exclusive_silver",     "costco_numbered", "cracked_ice", "crown", "crown_gold", "crown_silver", "current",     "current_excellent", "current_good", "current_mint", "current_near_mint", "current_very_good", "dark_prizm",     "dark_refractor", "diamond", "diamond_black", "diamond_chrome", "diamond_edition", "diamond_foil",     "diamond_gold", "diamond_matte", "diamond_numbered", "diamond_refractor", "diamond_silver", "diamond_standard",     "die_cut", "donruss_absolute", "donruss_absolute_aqua", "donruss_absolute_autograph", "donruss_absolute_black", "donruss_absolute_blue",     "donruss_absolute_dual", "donruss_absolute_gold", "donruss_absolute_green", "donruss_absolute_lime", "donruss_absolute_orange", "donruss_absolute_patch",     "donruss_absolute_pink", "donruss_absolute_purple", "donruss_absolute_red", "donruss_absolute_silver", "donruss_absolute_yellow", "donruss_black_box",     "donruss_black_box_aqua", "donruss_black_box_autograph", "donruss_black_box_black", "donruss_black_box_blue", "donruss_black_box_dual", "donruss_black_box_gold",     "donruss_black_box_green", "donruss_black_box_lime", "donruss_black_box_orange", "donruss_black_box_patch", "donruss_black_box_pink", "donruss_black_box_purple",     "donruss_black_box_red", "donruss_black_box_silver", "donruss_black_box_yellow", "donruss_certified", "donruss_certified_aqua", "donruss_certified_autograph",     "donruss_certified_black", "donruss_certified_blue", "donruss_certified_dual", "donruss_certified_gold", "donruss_certified_green", "donruss_certified_lime",     "donruss_certified_orange", "donruss_certified_patch", "donruss_certified_pink", "donruss_certified_purple", "donruss_certified_red", "donruss_certified_silver",     "donruss_certified_yellow", "donruss_clearly_authentic", "donruss_clearly_authentic_aqua", "donruss_clearly_authentic_autograph", "donruss_clearly_authentic_black", "donruss_clearly_authentic_blue",     "donruss_clearly_authentic_dual", "donruss_clearly_authentic_gold", "donruss_clearly_authentic_green", "donruss_clearly_authentic_lime", "donruss_clearly_authentic_orange", "donruss_clearly_authentic_patch",     "donruss_clearly_authentic_pink", "donruss_clearly_authentic_purple", "donruss_clearly_authentic_red", "donruss_clearly_authentic_silver", "donruss_clearly_authentic_yellow", "donruss_contenders",     "donruss_contenders_aqua", "donruss_contenders_autograph", "donruss_contenders_black", "donruss_contenders_blue", "donruss_contenders_dual", "donruss_contenders_gold",     "donruss_contenders_green", "donruss_contenders_lime", "donruss_contenders_orange", "donruss_contenders_patch", "donruss_contenders_pink", "donruss_contenders_purple",     "donruss_contenders_red", "donruss_contenders_silver", "donruss_contenders_yellow", "donruss_diamond_kings", "donruss_diamond_kings_aqua", "donruss_diamond_kings_autograph",     "donruss_diamond_kings_black", "donruss_diamond_kings_blue", "donruss_diamond_kings_dual", "donruss_diamond_kings_gold", "donruss_diamond_kings_green", "donruss_diamond_kings_lime",     "donruss_diamond_kings_orange", "donruss_diamond_kings_patch", "donruss_diamond_kings_pink", "donruss_diamond_kings_purple", "donruss_diamond_kings_red", "donruss_diamond_kings_silver",     "donruss_diamond_kings_yellow", "donruss_elite", "donruss_elite_aqua", "donruss_elite_autograph", "donruss_elite_black", "donruss_elite_blue",     "donruss_elite_dual", "donruss_elite_gold", "donruss_elite_green", "donruss_elite_lime", "donruss_elite_orange", "donruss_elite_patch",     "donruss_elite_pink", "donruss_elite_purple", "donruss_elite_red", "donruss_elite_series", "donruss_elite_series_aqua", "donruss_elite_series_autograph",     "donruss_elite_series_black", "donruss_elite_series_blue", "donruss_elite_series_dual", "donruss_elite_series_gold", "donruss_elite_series_green", "donruss_elite_series_lime",     "donruss_elite_series_orange", "donruss_elite_series_patch", "donruss_elite_series_pink", "donruss_elite_series_purple", "donruss_elite_series_red", "donruss_elite_series_silver",     "donruss_elite_series_yellow", "donruss_elite_silver", "donruss_elite_yellow", "donruss_fanatics_exclusive", "donruss_fanatics_exclusive_aqua", "donruss_fanatics_exclusive_autograph",     "donruss_fanatics_exclusive_black", "donruss_fanatics_exclusive_blue", "donruss_fanatics_exclusive_dual", "donruss_fanatics_exclusive_gold", "donruss_fanatics_exclusive_green", "donruss_fanatics_exclusive_lime",     "donruss_fanatics_exclusive_orange", "donruss_fanatics_exclusive_patch", "donruss_fanatics_exclusive_pink", "donruss_fanatics_exclusive_purple", "donruss_fanatics_exclusive_red", "donruss_fanatics_exclusive_silver",     "donruss_fanatics_exclusive_yellow", "donruss_illusions", "donruss_illusions_aqua", "donruss_illusions_autograph", "donruss_illusions_black", "donruss_illusions_blue",     "donruss_illusions_dual", "donruss_illusions_gold", "donruss_illusions_green", "donruss_illusions_lime", "donruss_illusions_orange", "donruss_illusions_patch",     "donruss_illusions_pink", "donruss_illusions_purple", "donruss_illusions_red", "donruss_illusions_silver", "donruss_illusions_yellow", "donruss_mosaic",     "donruss_mosaic_aqua", "donruss_mosaic_autograph", "donruss_mosaic_black", "donruss_mosaic_blue", "donruss_mosaic_dual", "donruss_mosaic_gold",     "donruss_mosaic_green", "donruss_mosaic_lime", "donruss_mosaic_orange", "donruss_mosaic_patch", "donruss_mosaic_pink", "donruss_mosaic_purple",     "donruss_mosaic_red", "donruss_mosaic_silver", "donruss_mosaic_yellow", "donruss_optic", "donruss_optic_aqua", "donruss_optic_autograph",     "donruss_optic_black", "donruss_optic_blue", "donruss_optic_dual", "donruss_optic_gold", "donruss_optic_green", "donruss_optic_lime",     "donruss_optic_orange", "donruss_optic_patch", "donruss_optic_pink", "donruss_optic_purple", "donruss_optic_red", "donruss_optic_silver",     "donruss_optic_yellow", "donruss_origins", "donruss_origins_aqua", "donruss_origins_autograph", "donruss_origins_black", "donruss_origins_blue",     "donruss_origins_dual", "donruss_origins_gold", "donruss_origins_green", "donruss_origins_lime", "donruss_origins_orange", "donruss_origins_patch",     "donruss_origins_pink", "donruss_origins_purple", "donruss_origins_red", "donruss_origins_silver", "donruss_origins_yellow", "donruss_press_proofs",     "donruss_press_proofs_aqua", "donruss_press_proofs_autograph", "donruss_press_proofs_black", "donruss_press_proofs_blue", "donruss_press_proofs_dual", "donruss_press_proofs_gold",     "donruss_press_proofs_green", "donruss_press_proofs_lime", "donruss_press_proofs_orange", "donruss_press_proofs_patch", "donruss_press_proofs_pink", "donruss_press_proofs_purple",     "donruss_press_proofs_red", "donruss_press_proofs_silver", "donruss_press_proofs_yellow", "donruss_rated_prospect", "donruss_rated_prospect_aqua", "donruss_rated_prospect_autograph",     "donruss_rated_prospect_black", "donruss_rated_prospect_blue", "donruss_rated_prospect_dual", "donruss_rated_prospect_gold", "donruss_rated_prospect_green", "donruss_rated_prospect_lime",     "donruss_rated_prospect_orange", "donruss_rated_prospect_patch", "donruss_rated_prospect_pink", "donruss_rated_prospect_purple", "donruss_rated_prospect_red", "donruss_rated_prospect_silver",     "donruss_rated_prospect_yellow", "donruss_rated_rookie", "donruss_rated_rookie_aqua", "donruss_rated_rookie_autograph", "donruss_rated_rookie_black", "donruss_rated_rookie_blue",     "donruss_rated_rookie_dual", "donruss_rated_rookie_edition", "donruss_rated_rookie_edition_aqua", "donruss_rated_rookie_edition_autograph", "donruss_rated_rookie_edition_black", "donruss_rated_rookie_edition_blue",     "donruss_rated_rookie_edition_dual", "donruss_rated_rookie_edition_gold", "donruss_rated_rookie_edition_green", "donruss_rated_rookie_edition_lime", "donruss_rated_rookie_edition_orange", "donruss_rated_rookie_edition_patch",     "donruss_rated_rookie_edition_pink", "donruss_rated_rookie_edition_purple", "donruss_rated_rookie_edition_red", "donruss_rated_rookie_edition_silver", "donruss_rated_rookie_edition_yellow", "donruss_rated_rookie_gold",     "donruss_rated_rookie_green", "donruss_rated_rookie_lime", "donruss_rated_rookie_orange", "donruss_rated_rookie_patch", "donruss_rated_rookie_pink", "donruss_rated_rookie_purple",     "donruss_rated_rookie_red", "donruss_rated_rookie_silver", "donruss_rated_rookie_yellow", "donruss_score", "donruss_score_aqua", "donruss_score_autograph",     "donruss_score_black", "donruss_score_blue", "donruss_score_dual", "donruss_score_gold", "donruss_score_green", "donruss_score_lime",     "donruss_score_orange", "donruss_score_patch", "donruss_score_pink", "donruss_score_purple", "donruss_score_red", "donruss_score_silver",     "donruss_score_yellow", "donruss_signature_series", "donruss_signature_series_aqua", "donruss_signature_series_autograph", "donruss_signature_series_black", "donruss_signature_series_blue",     "donruss_signature_series_dual", "donruss_signature_series_gold", "donruss_signature_series_green", "donruss_signature_series_lime", "donruss_signature_series_orange", "donruss_signature_series_patch",     "donruss_signature_series_pink", "donruss_signature_series_purple", "donruss_signature_series_red", "donruss_signature_series_silver", "donruss_signature_series_yellow", "donruss_the_rookies",     "donruss_the_rookies_aqua", "donruss_the_rookies_autograph", "donruss_the_rookies_black", "donruss_the_rookies_blue", "donruss_the_rookies_dual", "donruss_the_rookies_gold",     "donruss_the_rookies_green", "donruss_the_rookies_lime", "donruss_the_rookies_orange", "donruss_the_rookies_patch", "donruss_the_rookies_pink", "donruss_the_rookies_purple",     "donruss_the_rookies_red", "donruss_the_rookies_silver", "donruss_the_rookies_yellow", "donruss_threads", "donruss_threads_aqua", "donruss_threads_autograph",     "donruss_threads_black", "donruss_threads_blue", "donruss_threads_dual", "donruss_threads_gold", "donruss_threads_green", "donruss_threads_lime",     "donruss_threads_orange", "donruss_threads_patch", "donruss_threads_pink", "donruss_threads_prime", "donruss_threads_prime_aqua", "donruss_threads_prime_autograph",     "donruss_threads_prime_black", "donruss_threads_prime_blue", "donruss_threads_prime_dual", "donruss_threads_prime_gold", "donruss_threads_prime_green", "donruss_threads_prime_lime",     "donruss_threads_prime_orange", "donruss_threads_prime_patch", "donruss_threads_prime_pink", "donruss_threads_prime_purple", "donruss_threads_prime_red", "donruss_threads_prime_silver",     "donruss_threads_prime_yellow", "donruss_threads_purple", "donruss_threads_red", "donruss_threads_silver", "donruss_threads_triple", "donruss_threads_triple_aqua",     "donruss_threads_triple_autograph", "donruss_threads_triple_black", "donruss_threads_triple_blue", "donruss_threads_triple_dual", "donruss_threads_triple_gold", "donruss_threads_triple_green",     "donruss_threads_triple_lime", "donruss_threads_triple_orange", "donruss_threads_triple_patch", "donruss_threads_triple_pink", "donruss_threads_triple_purple", "donruss_threads_triple_red",     "donruss_threads_triple_silver", "donruss_threads_triple_yellow", "donruss_threads_yellow", "electric", "electric_chrome", "electric_foil",     "electric_matte", "electric_refractor", "electric_standard", "elite_box_black", "elite_box_gold", "elite_box_silver",     "embossed", "emerald", "emerald_black", "emerald_chrome", "emerald_edition", "emerald_foil",     "emerald_gold", "emerald_matte", "emerald_numbered", "emerald_refractor", "emerald_silver", "emerald_standard",     "encased_autograph", "encased_memorabilia", "encased_patch", "error_card", "evolution", "evolution_base",     "evolution_extreme", "evolution_legacy", "evolution_prime", "exclusive_numbered", "factory_set", "fanatics_exclusive",     "fanatics_hobby", "fanatics_numbered", "fanatics_numbered_gold", "fanatics_retail", "foil_holo", "foil_stamp",     "game_used", "game_worn", "game_worn_numbered", "game_worn_numbered_gold", "genesis", "genesis_black",     "genesis_blue", "genesis_gold", "genesis_red", "genesis_silver", "gloss_finish", "glow_in_dark",     "gold", "gold_chrome", "gold_foil", "gold_matte", "gold_numbered", "gold_refractor",     "gold_standard", "graded", "gradient", "gradient_black", "gradient_fire", "gradient_gold",     "gradient_ice", "gradient_ocean", "gradient_silver", "gradient_sunset", "gray", "gray_black",     "gray_gold", "gray_silver", "hall_of_fame", "hall_of_fame_edition", "hall_of_fame_gold", "hall_of_fame_silver",     "hand_colored", "hand_numbered", "hand_numbered_autograph", "hand_numbered_black", "hand_numbered_gold", "hand_numbered_patch",     "hand_numbered_silver", "hobby_exclusive", "hobby_exclusive_chrome", "hobby_exclusive_foil", "hobby_exclusive_matte", "hobby_exclusive_refractor",     "hobby_exclusive_standard", "hobby_numbered", "hologram", "hologram_black", "hologram_gold", "hologram_silver",     "holographic", "holographic_chrome", "holographic_foil", "holographic_matte", "holographic_refractor", "holographic_standard",     "insert_autograph", "insert_base", "insert_memorabilia", "insert_numbered", "insert_patch", "insert_rare",     "insert_ultra_rare", "insert_very_rare", "jersey", "jersey_numbered", "jersey_numbered_gold", "laser_cut",     "leaf_best", "leaf_best_black", "leaf_best_blue", "leaf_best_gold", "leaf_best_green", "leaf_best_pink",     "leaf_best_purple", "leaf_best_red", "leaf_best_silver", "leaf_black_box", "leaf_black_box_black", "leaf_black_box_blue",     "leaf_black_box_gold", "leaf_black_box_green", "leaf_black_box_pink", "leaf_black_box_purple", "leaf_black_box_red", "leaf_black_box_silver",     "leaf_certified", "leaf_certified_autographed", "leaf_certified_autographed_black", "leaf_certified_autographed_blue", "leaf_certified_autographed_gold", "leaf_certified_autographed_green",     "leaf_certified_autographed_pink", "leaf_certified_autographed_purple", "leaf_certified_autographed_red", "leaf_certified_autographed_silver", "leaf_certified_black", "leaf_certified_blue",     "leaf_certified_gold", "leaf_certified_green", "leaf_certified_pink", "leaf_certified_purple", "leaf_certified_red", "leaf_certified_silver",     "leaf_exclusive", "leaf_exclusive_black", "leaf_exclusive_blue", "leaf_exclusive_gold", "leaf_exclusive_green", "leaf_exclusive_pink",     "leaf_exclusive_purple", "leaf_exclusive_red", "leaf_exclusive_silver", "leaf_metal", "leaf_metal_black", "leaf_metal_blue",     "leaf_metal_gold", "leaf_metal_green", "leaf_metal_pink", "leaf_metal_purple", "leaf_metal_red", "leaf_metal_silver",     "leaf_premium", "leaf_premium_black", "leaf_premium_blue", "leaf_premium_gold", "leaf_premium_green", "leaf_premium_pink",     "leaf_premium_purple", "leaf_premium_red", "leaf_premium_silver", "leaf_signature_series", "leaf_signature_series_black", "leaf_signature_series_blue",     "leaf_signature_series_gold", "leaf_signature_series_green", "leaf_signature_series_pink", "leaf_signature_series_purple", "leaf_signature_series_red", "leaf_signature_series_silver",     "leaf_supreme", "leaf_supreme_black", "leaf_supreme_blue", "leaf_supreme_gold", "leaf_supreme_green", "leaf_supreme_pink",     "leaf_supreme_purple", "leaf_supreme_red", "leaf_supreme_silver", "leaf_trading_cards", "leaf_trading_cards_black", "leaf_trading_cards_blue",     "leaf_trading_cards_gold", "leaf_trading_cards_green", "leaf_trading_cards_pink", "leaf_trading_cards_purple", "leaf_trading_cards_red", "leaf_trading_cards_silver",     "legacy", "legacy_edition", "legacy_excellent", "legacy_gold", "legacy_good", "legacy_mint",     "legacy_near_mint", "legacy_silver", "legacy_very_good", "legend_edition", "legend_gold", "legend_silver",     "legends", "lenticular", "light_prizm", "light_refractor", "limited_1_of_1", "limited_1_of_10",     "limited_1_of_100", "limited_1_of_25", "limited_1_of_250", "limited_1_of_5", "limited_1_of_50", "limited_1_of_500",     "limited_edition", "low_serial", "low_serial_autograph", "low_serial_black", "low_serial_dual", "low_serial_gold",     "low_serial_patch", "low_serial_silver", "magic_4th_edition_artist_proof", "magic_4th_edition_foil", "magic_4th_edition_promo", "magic_4th_edition_regular",     "magic_4th_edition_textless", "magic_5th_edition_artist_proof", "magic_5th_edition_foil", "magic_5th_edition_promo", "magic_5th_edition_regular", "magic_5th_edition_textless",     "magic_alpha_artist_proof", "magic_alpha_foil", "magic_alpha_promo", "magic_alpha_regular", "magic_alpha_textless", "magic_beta_artist_proof",     "magic_beta_foil", "magic_beta_promo", "magic_beta_regular", "magic_beta_textless", "magic_invasion_artist_proof", "magic_invasion_foil",     "magic_invasion_promo", "magic_invasion_regular", "magic_invasion_textless", "magic_masques_artist_proof", "magic_masques_foil", "magic_masques_promo",     "magic_masques_regular", "magic_masques_textless", "magic_revised_artist_proof", "magic_revised_foil", "magic_revised_promo", "magic_revised_regular",     "magic_revised_textless", "magic_tempest_artist_proof", "magic_tempest_foil", "magic_tempest_promo", "magic_tempest_regular", "magic_tempest_textless",     "magic_unlimited_artist_proof", "magic_unlimited_foil", "magic_unlimited_promo", "magic_unlimited_regular", "magic_unlimited_textless", "magic_urza_legacy_artist_proof",     "magic_urza_legacy_foil", "magic_urza_legacy_promo", "magic_urza_legacy_regular", "magic_urza_legacy_textless", "manufactured_patch", "marble",     "marble_black", "marble_blue", "marble_green", "marble_purple", "marble_red", "marble_white",     "matrix", "matrix_black", "matrix_gold", "matrix_numbered", "matrix_silver", "matte",     "matte_finish", "mega_box", "mega_box_black", "mega_box_gold", "mega_box_silver", "memorabilia_numbered",     "memorabilia_numbered_gold", "memorabilia_numbered_silver", "metallic_ink", "milestone_edition", "milestone_gold", "milestone_silver",     "mirror_finish", "misprint", "modern", "modern_excellent", "modern_good", "modern_mint",     "modern_near_mint", "modern_very_good", "neon", "neon_black", "neon_blue", "neon_flash",     "neon_gold", "neon_green", "neon_icon", "neon_numbered", "neon_orange", "neon_pink",     "neon_pulse", "neon_purple", "neon_red", "neon_silver", "neon_spectral", "neon_wave",     "nexus", "nexus_gold", "nexus_silver", "numbered_to_10", "numbered_to_100", "numbered_to_100_gold",     "numbered_to_100_silver", "numbered_to_10_gold", "numbered_to_10_silver", "numbered_to_15", "numbered_to_150", "numbered_to_150_gold",     "numbered_to_150_silver", "numbered_to_15_gold", "numbered_to_15_silver", "numbered_to_20", "numbered_to_200", "numbered_to_200_gold",     "numbered_to_200_silver", "numbered_to_20_gold", "numbered_to_20_silver", "numbered_to_249", "numbered_to_249_gold", "numbered_to_249_silver",     "numbered_to_25", "numbered_to_250", "numbered_to_250_gold", "numbered_to_250_silver", "numbered_to_25_gold", "numbered_to_25_silver",     "numbered_to_30", "numbered_to_300", "numbered_to_300_gold", "numbered_to_300_silver", "numbered_to_30_gold", "numbered_to_30_silver",     "numbered_to_5", "numbered_to_50", "numbered_to_500", "numbered_to_500_gold", "numbered_to_500_silver", "numbered_to_50_gold",     "numbered_to_50_silver", "numbered_to_5_gold", "numbered_to_5_silver", "numbered_to_75", "numbered_to_750", "numbered_to_750_gold",     "numbered_to_750_silver", "numbered_to_75_gold", "numbered_to_75_silver", "numbered_to_99", "numbered_to_999", "numbered_to_999_gold",     "numbered_to_999_silver", "numbered_to_99_gold", "numbered_to_99_silver", "ombre", "one_of_one", "online_exclusive",     "online_exclusive_chrome", "online_exclusive_foil", "online_exclusive_matte", "online_exclusive_refractor", "online_exclusive_standard", "panini_black_base",     "panini_black_box", "panini_black_box_aqua", "panini_black_box_autograph", "panini_black_box_black", "panini_black_box_blue", "panini_black_box_dual",     "panini_black_box_gold", "panini_black_box_green", "panini_black_box_lime", "panini_black_box_memo", "panini_black_box_orange", "panini_black_box_patch",     "panini_black_box_pink", "panini_black_box_purple", "panini_black_box_red", "panini_black_box_silver", "panini_black_box_tier_1", "panini_black_box_tier_2",     "panini_black_box_tier_3", "panini_black_box_triple", "panini_black_box_yellow", "panini_black_pandora", "panini_black_pandora_autograph", "panini_black_pandora_autograph_gold",     "panini_black_pandora_autograph_silver", "panini_black_pandora_black", "panini_black_pandora_blue", "panini_black_pandora_clearly_authentic", "panini_black_pandora_clearly_authentic_gold", "panini_black_pandora_dual",     "panini_black_pandora_fractured", "panini_black_pandora_fractured_gold", "panini_black_pandora_fractured_silver", "panini_black_pandora_gold", "panini_black_pandora_green", "panini_black_pandora_matte_refractor",     "panini_black_pandora_memo", "panini_black_pandora_orange", "panini_black_pandora_patch", "panini_black_pandora_patch_gold", "panini_black_pandora_patch_silver", "panini_black_pandora_pink",     "panini_black_pandora_press_proof", "panini_black_pandora_press_proof_black", "panini_black_pandora_prizm", "panini_black_pandora_prizm_black", "panini_black_pandora_prizm_blue", "panini_black_pandora_prizm_gold",     "panini_black_pandora_prizm_red", "panini_black_pandora_prizm_silver", "panini_black_pandora_purple", "panini_black_pandora_rated_rookie", "panini_black_pandora_rated_rookie_gold", "panini_black_pandora_red",     "panini_black_pandora_refractor", "panini_black_pandora_refractor_gold", "panini_black_pandora_refractor_silver", "panini_black_pandora_silver", "panini_black_pandora_swatch", "panini_black_pandora_swatch_gold",     "panini_black_pandora_swatch_silver", "panini_black_pandora_triple", "panini_black_pandora_xfractor", "panini_black_pandora_xfractor_gold", "panini_black_pandora_xfractor_silver", "panini_black_pandora_yellow",     "panini_black_refractor", "panini_black_xfractor", "panini_blue_black_pandora", "panini_blue_black_pandora_autograph", "panini_blue_black_pandora_autograph_gold", "panini_blue_black_pandora_black",     "panini_blue_black_pandora_clearly_authentic", "panini_blue_black_pandora_dual", "panini_blue_black_pandora_fractured", "panini_blue_black_pandora_fractured_gold", "panini_blue_black_pandora_gold", "panini_blue_black_pandora_matte_refractor",     "panini_blue_black_pandora_patch", "panini_blue_black_pandora_patch_gold", "panini_blue_black_pandora_press_proof", "panini_blue_black_pandora_prizm", "panini_blue_black_pandora_prizm_gold", "panini_blue_black_pandora_prizm_silver",     "panini_blue_black_pandora_rated_rookie", "panini_blue_black_pandora_refractor", "panini_blue_black_pandora_refractor_gold", "panini_blue_black_pandora_silver", "panini_blue_black_pandora_swatch", "panini_blue_black_pandora_swatch_gold",     "panini_blue_black_pandora_triple", "panini_blue_black_pandora_xfractor", "panini_blue_black_pandora_xfractor_gold", "panini_blue_pandora", "panini_blue_pandora_autograph", "panini_blue_pandora_autograph_gold",     "panini_blue_pandora_autograph_silver", "panini_blue_pandora_black", "panini_blue_pandora_clearly_authentic", "panini_blue_pandora_clearly_authentic_gold", "panini_blue_pandora_dual", "panini_blue_pandora_fractured",     "panini_blue_pandora_fractured_gold", "panini_blue_pandora_fractured_silver", "panini_blue_pandora_gold", "panini_blue_pandora_matte_refractor", "panini_blue_pandora_memo", "panini_blue_pandora_patch",     "panini_blue_pandora_patch_gold", "panini_blue_pandora_patch_silver", "panini_blue_pandora_press_proof", "panini_blue_pandora_press_proof_black", "panini_blue_pandora_prizm", "panini_blue_pandora_prizm_black",     "panini_blue_pandora_prizm_blue", "panini_blue_pandora_prizm_gold", "panini_blue_pandora_prizm_red", "panini_blue_pandora_prizm_silver", "panini_blue_pandora_rated_rookie", "panini_blue_pandora_rated_rookie_gold",     "panini_blue_pandora_refractor", "panini_blue_pandora_refractor_gold", "panini_blue_pandora_refractor_silver", "panini_blue_pandora_silver", "panini_blue_pandora_swatch", "panini_blue_pandora_swatch_gold",     "panini_blue_pandora_swatch_silver", "panini_blue_pandora_triple", "panini_blue_pandora_xfractor", "panini_blue_pandora_xfractor_gold", "panini_blue_pandora_xfractor_silver", "panini_blue_refractor",     "panini_blue_xfractor", "panini_certified", "panini_certified_aqua", "panini_certified_autograph", "panini_certified_autographed", "panini_certified_autographed_aqua",     "panini_certified_autographed_autograph", "panini_certified_autographed_black", "panini_certified_autographed_blue", "panini_certified_autographed_dual", "panini_certified_autographed_gold", "panini_certified_autographed_green",     "panini_certified_autographed_lime", "panini_certified_autographed_memo", "panini_certified_autographed_orange", "panini_certified_autographed_patch", "panini_certified_autographed_pink", "panini_certified_autographed_purple",     "panini_certified_autographed_red", "panini_certified_autographed_silver", "panini_certified_autographed_tier_1", "panini_certified_autographed_tier_2", "panini_certified_autographed_tier_3", "panini_certified_autographed_triple",     "panini_certified_autographed_yellow", "panini_certified_black", "panini_certified_blue", "panini_certified_dual", "panini_certified_gold", "panini_certified_green",     "panini_certified_lime", "panini_certified_memo", "panini_certified_mirror", "panini_certified_mirror_aqua", "panini_certified_mirror_autograph", "panini_certified_mirror_black",     "panini_certified_mirror_blue", "panini_certified_mirror_dual", "panini_certified_mirror_gold", "panini_certified_mirror_green", "panini_certified_mirror_lime", "panini_certified_mirror_memo",     "panini_certified_mirror_orange", "panini_certified_mirror_patch", "panini_certified_mirror_pink", "panini_certified_mirror_purple", "panini_certified_mirror_red", "panini_certified_mirror_silver",     "panini_certified_mirror_tier_1", "panini_certified_mirror_tier_2", "panini_certified_mirror_tier_3", "panini_certified_mirror_triple", "panini_certified_mirror_yellow", "panini_certified_orange",     "panini_certified_patch", "panini_certified_pink", "panini_certified_purple", "panini_certified_red", "panini_certified_silver", "panini_certified_tier_1",     "panini_certified_tier_2", "panini_certified_tier_3", "panini_certified_triple", "panini_certified_yellow", "panini_clearly_authentic", "panini_clearly_authentic_aqua",     "panini_clearly_authentic_autograph", "panini_clearly_authentic_black", "panini_clearly_authentic_blue", "panini_clearly_authentic_dual", "panini_clearly_authentic_gold", "panini_clearly_authentic_green",     "panini_clearly_authentic_lime", "panini_clearly_authentic_memo", "panini_clearly_authentic_orange", "panini_clearly_authentic_patch", "panini_clearly_authentic_pink", "panini_clearly_authentic_purple",     "panini_clearly_authentic_red", "panini_clearly_authentic_silver", "panini_clearly_authentic_tier_1", "panini_clearly_authentic_tier_2", "panini_clearly_authentic_tier_3", "panini_clearly_authentic_triple",     "panini_clearly_authentic_yellow", "panini_contenders", "panini_contenders_aqua", "panini_contenders_autograph", "panini_contenders_black", "panini_contenders_blue",     "panini_contenders_dual", "panini_contenders_gold", "panini_contenders_green", "panini_contenders_lime", "panini_contenders_memo", "panini_contenders_orange",     "panini_contenders_patch", "panini_contenders_pink", "panini_contenders_purple", "panini_contenders_red", "panini_contenders_silver", "panini_contenders_tier_1",     "panini_contenders_tier_2", "panini_contenders_tier_3", "panini_contenders_triple", "panini_contenders_yellow", "panini_crown_royale", "panini_crown_royale_aqua",     "panini_crown_royale_autograph", "panini_crown_royale_black", "panini_crown_royale_blue", "panini_crown_royale_dual", "panini_crown_royale_gold", "panini_crown_royale_green",     "panini_crown_royale_lime", "panini_crown_royale_memo", "panini_crown_royale_orange", "panini_crown_royale_patch", "panini_crown_royale_pink", "panini_crown_royale_purple",     "panini_crown_royale_red", "panini_crown_royale_silver", "panini_crown_royale_tier_1", "panini_crown_royale_tier_2", "panini_crown_royale_tier_3", "panini_crown_royale_triple",     "panini_crown_royale_yellow", "panini_de_elite", "panini_de_elite_gold", "panini_de_elite_silver", "panini_distinctly", "panini_distinctly_autograph",     "panini_distinctly_black", "panini_distinctly_gold", "panini_distinctly_patch", "panini_distinctly_refractor", "panini_distinctly_silver", "panini_dragon",     "panini_dragon_autograph", "panini_dragon_autograph_gold", "panini_dragon_autograph_silver", "panini_dragon_black", "panini_dragon_blue", "panini_dragon_clearly_authentic",     "panini_dragon_clearly_authentic_gold", "panini_dragon_color_blast", "panini_dragon_color_blast_black", "panini_dragon_color_blast_blue", "panini_dragon_color_blast_gold", "panini_dragon_color_blast_red",     "panini_dragon_color_blast_silver", "panini_dragon_dragon_scale", "panini_dragon_dragon_scale_black", "panini_dragon_dragon_scale_blue", "panini_dragon_dragon_scale_gold", "panini_dragon_dragon_scale_red",     "panini_dragon_dragon_scale_silver", "panini_dragon_dual", "panini_dragon_fractured", "panini_dragon_fractured_gold", "panini_dragon_fractured_silver", "panini_dragon_gold",     "panini_dragon_green", "panini_dragon_matte_refractor", "panini_dragon_matte_refractor_gold", "panini_dragon_memo", "panini_dragon_orange", "panini_dragon_patch",     "panini_dragon_patch_gold", "panini_dragon_patch_silver", "panini_dragon_pink", "panini_dragon_press_proof", "panini_dragon_press_proof_black", "panini_dragon_prizm",     "panini_dragon_prizm_black", "panini_dragon_prizm_blue", "panini_dragon_prizm_gold", "panini_dragon_prizm_red", "panini_dragon_prizm_silver", "panini_dragon_purple",     "panini_dragon_rated_rookie", "panini_dragon_rated_rookie_gold", "panini_dragon_rated_rookie_silver", "panini_dragon_red", "panini_dragon_refractor", "panini_dragon_refractor_gold",     "panini_dragon_refractor_silver", "panini_dragon_silver", "panini_dragon_swatch", "panini_dragon_swatch_gold", "panini_dragon_swatch_silver", "panini_dragon_triple",     "panini_dragon_xfractor", "panini_dragon_xfractor_gold", "panini_dragon_xfractor_silver", "panini_dragon_yellow", "panini_elements", "panini_elements_aqua",     "panini_elements_autograph", "panini_elements_black", "panini_elements_blue", "panini_elements_dual", "panini_elements_gold", "panini_elements_green",     "panini_elements_lime", "panini_elements_memo", "panini_elements_orange", "panini_elements_patch", "panini_elements_pink", "panini_elements_purple",     "panini_elements_red", "panini_elements_silver", "panini_elements_tier_1", "panini_elements_tier_2", "panini_elements_tier_3", "panini_elements_triple",     "panini_elements_yellow", "panini_encased", "panini_encased_aqua", "panini_encased_autograph", "panini_encased_black", "panini_encased_blue",     "panini_encased_dual", "panini_encased_gold", "panini_encased_green", "panini_encased_lime", "panini_encased_memo", "panini_encased_orange",     "panini_encased_patch", "panini_encased_pink", "panini_encased_purple", "panini_encased_red", "panini_encased_silver", "panini_encased_tier_1",     "panini_encased_tier_2", "panini_encased_tier_3", "panini_encased_triple", "panini_encased_yellow", "panini_epixx", "panini_epixx_aqua",     "panini_epixx_autograph", "panini_epixx_black", "panini_epixx_blue", "panini_epixx_dual", "panini_epixx_gold", "panini_epixx_green",     "panini_epixx_lime", "panini_epixx_memo", "panini_epixx_orange", "panini_epixx_patch", "panini_epixx_pink", "panini_epixx_purple",     "panini_epixx_red", "panini_epixx_silver", "panini_epixx_tier_1", "panini_epixx_tier_2", "panini_epixx_tier_3", "panini_epixx_triple",     "panini_epixx_yellow", "panini_faces_game", "panini_faces_game_autograph", "panini_faces_game_black", "panini_faces_game_gold", "panini_faces_game_patch",     "panini_faces_game_silver", "panini_flawless", "panini_flawless_aqua", "panini_flawless_autograph", "panini_flawless_black", "panini_flawless_blue",     "panini_flawless_dual", "panini_flawless_gold", "panini_flawless_green", "panini_flawless_lime", "panini_flawless_memo", "panini_flawless_orange",     "panini_flawless_patch", "panini_flawless_pink", "panini_flawless_purple", "panini_flawless_red", "panini_flawless_silver", "panini_flawless_tier_1",     "panini_flawless_tier_2", "panini_flawless_tier_3", "panini_flawless_triple", "panini_flawless_yellow", "panini_fractured", "panini_fractured_gold",     "panini_fractured_silver", "panini_gold_black_pandora", "panini_gold_black_pandora_autograph", "panini_gold_black_pandora_autograph_gold", "panini_gold_black_pandora_black", "panini_gold_black_pandora_clearly_authentic",     "panini_gold_black_pandora_dual", "panini_gold_black_pandora_fractured", "panini_gold_black_pandora_fractured_gold", "panini_gold_black_pandora_gold", "panini_gold_black_pandora_matte_refractor", "panini_gold_black_pandora_patch",     "panini_gold_black_pandora_patch_gold", "panini_gold_black_pandora_press_proof", "panini_gold_black_pandora_prizm", "panini_gold_black_pandora_prizm_gold", "panini_gold_black_pandora_prizm_silver", "panini_gold_black_pandora_rated_rookie",     "panini_gold_black_pandora_refractor", "panini_gold_black_pandora_refractor_gold", "panini_gold_black_pandora_silver", "panini_gold_black_pandora_swatch", "panini_gold_black_pandora_swatch_gold", "panini_gold_black_pandora_triple",     "panini_gold_black_pandora_xfractor", "panini_gold_black_pandora_xfractor_gold", "panini_gold_pandora", "panini_gold_pandora_autograph", "panini_gold_pandora_autograph_gold", "panini_gold_pandora_autograph_silver",     "panini_gold_pandora_black", "panini_gold_pandora_clearly_authentic", "panini_gold_pandora_clearly_authentic_gold", "panini_gold_pandora_dual", "panini_gold_pandora_fractured", "panini_gold_pandora_fractured_gold",     "panini_gold_pandora_fractured_silver", "panini_gold_pandora_gold", "panini_gold_pandora_matte_refractor", "panini_gold_pandora_memo", "panini_gold_pandora_patch", "panini_gold_pandora_patch_gold",     "panini_gold_pandora_patch_silver", "panini_gold_pandora_press_proof", "panini_gold_pandora_press_proof_black", "panini_gold_pandora_prizm", "panini_gold_pandora_prizm_black", "panini_gold_pandora_prizm_blue",     "panini_gold_pandora_prizm_gold", "panini_gold_pandora_prizm_red", "panini_gold_pandora_prizm_silver", "panini_gold_pandora_rated_rookie", "panini_gold_pandora_rated_rookie_gold", "panini_gold_pandora_refractor",     "panini_gold_pandora_refractor_gold", "panini_gold_pandora_refractor_silver", "panini_gold_pandora_silver", "panini_gold_pandora_swatch", "panini_gold_pandora_swatch_gold", "panini_gold_pandora_swatch_silver",     "panini_gold_pandora_triple", "panini_gold_pandora_xfractor", "panini_gold_pandora_xfractor_gold", "panini_gold_pandora_xfractor_silver", "panini_gold_standard", "panini_gold_standard_autograph",     "panini_gold_standard_black", "panini_gold_standard_gold", "panini_gold_standard_patch", "panini_gold_standard_platinum", "panini_gold_standard_refractor", "panini_gold_standard_silver",     "panini_green_black_pandora", "panini_green_black_pandora_autograph", "panini_green_black_pandora_autograph_gold", "panini_green_black_pandora_black", "panini_green_black_pandora_clearly_authentic", "panini_green_black_pandora_dual",     "panini_green_black_pandora_fractured", "panini_green_black_pandora_fractured_gold", "panini_green_black_pandora_gold", "panini_green_black_pandora_matte_refractor", "panini_green_black_pandora_patch", "panini_green_black_pandora_patch_gold",     "panini_green_black_pandora_press_proof", "panini_green_black_pandora_prizm", "panini_green_black_pandora_prizm_gold", "panini_green_black_pandora_prizm_silver", "panini_green_black_pandora_rated_rookie", "panini_green_black_pandora_refractor",     "panini_green_black_pandora_refractor_gold", "panini_green_black_pandora_silver", "panini_green_black_pandora_swatch", "panini_green_black_pandora_swatch_gold", "panini_green_black_pandora_triple", "panini_green_black_pandora_xfractor",     "panini_green_black_pandora_xfractor_gold", "panini_green_pandora", "panini_green_pandora_autograph", "panini_green_pandora_autograph_gold", "panini_green_pandora_autograph_silver", "panini_green_pandora_black",     "panini_green_pandora_clearly_authentic", "panini_green_pandora_clearly_authentic_gold", "panini_green_pandora_dual", "panini_green_pandora_fractured", "panini_green_pandora_fractured_gold", "panini_green_pandora_fractured_silver",     "panini_green_pandora_gold", "panini_green_pandora_matte_refractor", "panini_green_pandora_memo", "panini_green_pandora_patch", "panini_green_pandora_patch_gold", "panini_green_pandora_patch_silver",     "panini_green_pandora_press_proof", "panini_green_pandora_press_proof_black", "panini_green_pandora_prizm", "panini_green_pandora_prizm_black", "panini_green_pandora_prizm_blue", "panini_green_pandora_prizm_gold",     "panini_green_pandora_prizm_red", "panini_green_pandora_prizm_silver", "panini_green_pandora_rated_rookie", "panini_green_pandora_rated_rookie_gold", "panini_green_pandora_refractor", "panini_green_pandora_refractor_gold",     "panini_green_pandora_refractor_silver", "panini_green_pandora_silver", "panini_green_pandora_swatch", "panini_green_pandora_swatch_gold", "panini_green_pandora_swatch_silver", "panini_green_pandora_triple",     "panini_green_pandora_xfractor", "panini_green_pandora_xfractor_gold", "panini_green_pandora_xfractor_silver", "panini_illusions", "panini_illusions_aqua", "panini_illusions_autograph",     "panini_illusions_black", "panini_illusions_blue", "panini_illusions_dual", "panini_illusions_gold", "panini_illusions_green", "panini_illusions_lime",     "panini_illusions_memo", "panini_illusions_orange", "panini_illusions_patch", "panini_illusions_pink", "panini_illusions_purple", "panini_illusions_red",     "panini_illusions_silver", "panini_illusions_tier_1", "panini_illusions_tier_2", "panini_illusions_tier_3", "panini_illusions_triple", "panini_illusions_yellow",     "panini_immaculate", "panini_immaculate_aqua", "panini_immaculate_autograph", "panini_immaculate_black", "panini_immaculate_blue", "panini_immaculate_dual",     "panini_immaculate_gold", "panini_immaculate_green", "panini_immaculate_lime", "panini_immaculate_memo", "panini_immaculate_orange", "panini_immaculate_patch",     "panini_immaculate_pink", "panini_immaculate_purple", "panini_immaculate_red", "panini_immaculate_silver", "panini_immaculate_tier_1", "panini_immaculate_tier_2",     "panini_immaculate_tier_3", "panini_immaculate_triple", "panini_immaculate_yellow", "panini_infinite", "panini_infinite_autograph", "panini_infinite_black",     "panini_infinite_gold", "panini_infinite_patch", "panini_infinite_refractor", "panini_infinite_silver", "panini_inscriptions", "panini_inscriptions_autograph",     "panini_inscriptions_autograph_gold", "panini_inscriptions_gold", "panini_inscriptions_patch", "panini_inscriptions_patch_gold", "panini_inscriptions_silver", "panini_instant",     "panini_instant_autograph", "panini_instant_duo", "panini_instant_gold", "panini_instant_patch", "panini_instant_refractor", "panini_instant_retail",     "panini_instant_retail_autograph", "panini_instant_retail_gold", "panini_instant_retail_silver", "panini_instant_silver", "panini_jersey_collection", "panini_jersey_collection_aqua",     "panini_jersey_collection_autograph", "panini_jersey_collection_black", "panini_jersey_collection_blue", "panini_jersey_collection_dual", "panini_jersey_collection_gold", "panini_jersey_collection_green",     "panini_jersey_collection_lime", "panini_jersey_collection_memo", "panini_jersey_collection_orange", "panini_jersey_collection_patch", "panini_jersey_collection_pink", "panini_jersey_collection_purple",     "panini_jersey_collection_red", "panini_jersey_collection_silver", "panini_jersey_collection_tier_1", "panini_jersey_collection_tier_2", "panini_jersey_collection_tier_3", "panini_jersey_collection_triple",     "panini_jersey_collection_yellow", "panini_lasers", "panini_lasers_autograph", "panini_lasers_black", "panini_lasers_blue", "panini_lasers_dual",     "panini_lasers_fractured", "panini_lasers_gold", "panini_lasers_green", "panini_lasers_orange", "panini_lasers_patch", "panini_lasers_pink",     "panini_lasers_prizm", "panini_lasers_prizm_gold", "panini_lasers_purple", "panini_lasers_rated_rookie", "panini_lasers_red", "panini_lasers_refractor",     "panini_lasers_silver", "panini_lasers_swatch", "panini_lasers_triple", "panini_lasers_xfractor", "panini_legacy", "panini_legacy_aqua",     "panini_legacy_autograph", "panini_legacy_black", "panini_legacy_blue", "panini_legacy_collection", "panini_legacy_collection_aqua", "panini_legacy_collection_autograph",     "panini_legacy_collection_black", "panini_legacy_collection_blue", "panini_legacy_collection_dual", "panini_legacy_collection_gold", "panini_legacy_collection_green", "panini_legacy_collection_lime",     "panini_legacy_collection_memo", "panini_legacy_collection_orange", "panini_legacy_collection_patch", "panini_legacy_collection_pink", "panini_legacy_collection_purple", "panini_legacy_collection_red",     "panini_legacy_collection_silver", "panini_legacy_collection_tier_1", "panini_legacy_collection_tier_2", "panini_legacy_collection_tier_3", "panini_legacy_collection_triple", "panini_legacy_collection_yellow",     "panini_legacy_dual", "panini_legacy_gold", "panini_legacy_green", "panini_legacy_lime", "panini_legacy_memo", "panini_legacy_orange",     "panini_legacy_patch", "panini_legacy_pink", "panini_legacy_purple", "panini_legacy_red", "panini_legacy_silver", "panini_legacy_tier_1",     "panini_legacy_tier_2", "panini_legacy_tier_3", "panini_legacy_triple", "panini_legacy_yellow", "panini_luminance", "panini_luminance_autograph",     "panini_luminance_black", "panini_luminance_gold", "panini_luminance_patch", "panini_luminance_refractor", "panini_luminance_silver", "panini_luminaries",     "panini_luminaries_aqua", "panini_luminaries_autograph", "panini_luminaries_black", "panini_luminaries_blue", "panini_luminaries_dual", "panini_luminaries_gold",     "panini_luminaries_green", "panini_luminaries_lime", "panini_luminaries_memo", "panini_luminaries_orange", "panini_luminaries_patch", "panini_luminaries_pink",     "panini_luminaries_purple", "panini_luminaries_red", "panini_luminaries_silver", "panini_luminaries_tier_1", "panini_luminaries_tier_2", "panini_luminaries_tier_3",     "panini_luminaries_triple", "panini_luminaries_yellow", "panini_majestic", "panini_majestic_aqua", "panini_majestic_autograph", "panini_majestic_black",     "panini_majestic_blue", "panini_majestic_dual", "panini_majestic_gold", "panini_majestic_green", "panini_majestic_lime", "panini_majestic_memo",     "panini_majestic_orange", "panini_majestic_patch", "panini_majestic_pink", "panini_majestic_purple", "panini_majestic_red", "panini_majestic_silver",     "panini_majestic_tier_1", "panini_majestic_tier_2", "panini_majestic_tier_3", "panini_majestic_triple", "panini_majestic_yellow", "panini_momentum",     "panini_momentum_autograph", "panini_momentum_black", "panini_momentum_blue", "panini_momentum_dual", "panini_momentum_gold", "panini_momentum_green",     "panini_momentum_patch", "panini_momentum_prizm", "panini_momentum_red", "panini_momentum_refractor", "panini_momentum_retail", "panini_momentum_retail_autograph",     "panini_momentum_retail_gold", "panini_momentum_retail_patch", "panini_momentum_retail_silver", "panini_momentum_silver", "panini_national_treasure", "panini_national_treasure_aqua",     "panini_national_treasure_autograph", "panini_national_treasure_black", "panini_national_treasure_blue", "panini_national_treasure_dual", "panini_national_treasure_gold", "panini_national_treasure_green",     "panini_national_treasure_lime", "panini_national_treasure_memo", "panini_national_treasure_orange", "panini_national_treasure_patch", "panini_national_treasure_pink", "panini_national_treasure_purple",     "panini_national_treasure_red", "panini_national_treasure_silver", "panini_national_treasure_tier_1", "panini_national_treasure_tier_2", "panini_national_treasure_tier_3", "panini_national_treasure_triple",     "panini_national_treasure_yellow", "panini_noir", "panini_noir_aqua", "panini_noir_autograph", "panini_noir_black", "panini_noir_blue",     "panini_noir_dual", "panini_noir_gold", "panini_noir_green", "panini_noir_lime", "panini_noir_memo", "panini_noir_orange",     "panini_noir_patch", "panini_noir_pink", "panini_noir_purple", "panini_noir_red", "panini_noir_silver", "panini_noir_tier_1",     "panini_noir_tier_2", "panini_noir_tier_3", "panini_noir_triple", "panini_noir_yellow", "panini_obsidian", "panini_obsidian_aqua",     "panini_obsidian_autograph", "panini_obsidian_black", "panini_obsidian_blue", "panini_obsidian_dual", "panini_obsidian_gold", "panini_obsidian_green",     "panini_obsidian_lime", "panini_obsidian_memo", "panini_obsidian_orange", "panini_obsidian_patch", "panini_obsidian_pink", "panini_obsidian_purple",     "panini_obsidian_red", "panini_obsidian_silver", "panini_obsidian_tier_1", "panini_obsidian_tier_2", "panini_obsidian_tier_3", "panini_obsidian_triple",     "panini_obsidian_yellow", "panini_one_step_beyond", "panini_one_step_beyond_aqua", "panini_one_step_beyond_autograph", "panini_one_step_beyond_black", "panini_one_step_beyond_blue",     "panini_one_step_beyond_dual", "panini_one_step_beyond_gold", "panini_one_step_beyond_green", "panini_one_step_beyond_lime", "panini_one_step_beyond_memo", "panini_one_step_beyond_orange",     "panini_one_step_beyond_patch", "panini_one_step_beyond_pink", "panini_one_step_beyond_purple", "panini_one_step_beyond_red", "panini_one_step_beyond_silver", "panini_one_step_beyond_tier_1",     "panini_one_step_beyond_tier_2", "panini_one_step_beyond_tier_3", "panini_one_step_beyond_triple", "panini_one_step_beyond_yellow", "panini_optic", "panini_optic_aqua",     "panini_optic_autograph", "panini_optic_black", "panini_optic_black_base", "panini_optic_black_refractor", "panini_optic_black_xfractor", "panini_optic_blue",     "panini_optic_clearly_authentic", "panini_optic_clearly_authentic_black", "panini_optic_clearly_authentic_gold", "panini_optic_clearly_authentic_silver", "panini_optic_color_blast", "panini_optic_color_blast_black",     "panini_optic_color_blast_blue", "panini_optic_color_blast_gold", "panini_optic_color_blast_green", "panini_optic_color_blast_purple", "panini_optic_color_blast_red", "panini_optic_color_blast_silver",     "panini_optic_dual", "panini_optic_fanatics_amethyst", "panini_optic_fanatics_diamond", "panini_optic_fanatics_emerald", "panini_optic_fanatics_ruby", "panini_optic_fanatics_sapphire",     "panini_optic_gold", "panini_optic_green", "panini_optic_holo_refractor", "panini_optic_lime", "panini_optic_matte_refractor", "panini_optic_memo",     "panini_optic_orange", "panini_optic_patch", "panini_optic_pink", "panini_optic_press_proof", "panini_optic_press_proof_black", "panini_optic_press_proof_gold",     "panini_optic_purple", "panini_optic_rated_rookie", "panini_optic_rated_rookie_black", "panini_optic_rated_rookie_gold", "panini_optic_rated_rookie_refractor", "panini_optic_rated_rookie_silver",     "panini_optic_red", "panini_optic_silver", "panini_optic_swatch", "panini_optic_swatch_gold", "panini_optic_swatch_silver", "panini_optic_tier_1",     "panini_optic_tier_2", "panini_optic_tier_3", "panini_optic_triple", "panini_optic_xfractor", "panini_optic_xfractor_black", "panini_optic_xfractor_gold",     "panini_optic_xfractor_silver", "panini_optic_yellow", "panini_orange_black_pandora", "panini_orange_black_pandora_autograph", "panini_orange_black_pandora_autograph_gold", "panini_orange_black_pandora_black",     "panini_orange_black_pandora_clearly_authentic", "panini_orange_black_pandora_dual", "panini_orange_black_pandora_fractured", "panini_orange_black_pandora_fractured_gold", "panini_orange_black_pandora_gold", "panini_orange_black_pandora_matte_refractor",     "panini_orange_black_pandora_patch", "panini_orange_black_pandora_patch_gold", "panini_orange_black_pandora_press_proof", "panini_orange_black_pandora_prizm", "panini_orange_black_pandora_prizm_gold", "panini_orange_black_pandora_prizm_silver",     "panini_orange_black_pandora_rated_rookie", "panini_orange_black_pandora_refractor", "panini_orange_black_pandora_refractor_gold", "panini_orange_black_pandora_silver", "panini_orange_black_pandora_swatch", "panini_orange_black_pandora_swatch_gold",     "panini_orange_black_pandora_triple", "panini_orange_black_pandora_xfractor", "panini_orange_black_pandora_xfractor_gold", "panini_orange_pandora", "panini_orange_pandora_autograph", "panini_orange_pandora_autograph_gold",     "panini_orange_pandora_autograph_silver", "panini_orange_pandora_black", "panini_orange_pandora_clearly_authentic", "panini_orange_pandora_clearly_authentic_gold", "panini_orange_pandora_dual", "panini_orange_pandora_fractured",     "panini_orange_pandora_fractured_gold", "panini_orange_pandora_fractured_silver", "panini_orange_pandora_gold", "panini_orange_pandora_matte_refractor", "panini_orange_pandora_memo", "panini_orange_pandora_patch",     "panini_orange_pandora_patch_gold", "panini_orange_pandora_patch_silver", "panini_orange_pandora_press_proof", "panini_orange_pandora_press_proof_black", "panini_orange_pandora_prizm", "panini_orange_pandora_prizm_black",     "panini_orange_pandora_prizm_blue", "panini_orange_pandora_prizm_gold", "panini_orange_pandora_prizm_red", "panini_orange_pandora_prizm_silver", "panini_orange_pandora_rated_rookie", "panini_orange_pandora_rated_rookie_gold",     "panini_orange_pandora_refractor", "panini_orange_pandora_refractor_gold", "panini_orange_pandora_refractor_silver", "panini_orange_pandora_silver", "panini_orange_pandora_swatch", "panini_orange_pandora_swatch_gold",     "panini_orange_pandora_swatch_silver", "panini_orange_pandora_triple", "panini_orange_pandora_xfractor", "panini_orange_pandora_xfractor_gold", "panini_orange_pandora_xfractor_silver", "panini_pandora",     "panini_pandora_autograph", "panini_pandora_black", "panini_pandora_black_base", "panini_pandora_blue", "panini_pandora_clearly_authentic", "panini_pandora_clearly_authentic_gold",     "panini_pandora_dual", "panini_pandora_fractured", "panini_pandora_fractured_gold", "panini_pandora_fractured_silver", "panini_pandora_gold", "panini_pandora_green",     "panini_pandora_matte_refractor", "panini_pandora_orange", "panini_pandora_patch", "panini_pandora_pink", "panini_pandora_press_proof", "panini_pandora_press_proof_black",     "panini_pandora_prizm", "panini_pandora_prizm_black", "panini_pandora_prizm_blue", "panini_pandora_prizm_gold", "panini_pandora_prizm_red", "panini_pandora_prizm_silver",     "panini_pandora_purple", "panini_pandora_rated_rookie", "panini_pandora_rated_rookie_gold", "panini_pandora_red", "panini_pandora_refractor", "panini_pandora_refractor_gold",     "panini_pandora_refractor_silver", "panini_pandora_silver", "panini_pandora_swatch", "panini_pandora_swatch_gold", "panini_pandora_swatch_silver", "panini_pandora_triple",     "panini_pandora_xfractor", "panini_pandora_xfractor_gold", "panini_pandora_xfractor_silver", "panini_pandora_yellow", "panini_partners", "panini_partners_autograph",     "panini_partners_gold", "panini_partners_patch", "panini_partners_refractor", "panini_partners_silver", "panini_phoenix", "panini_phoenix_aqua",     "panini_phoenix_autograph", "panini_phoenix_black", "panini_phoenix_blue", "panini_phoenix_dual", "panini_phoenix_gold", "panini_phoenix_green",     "panini_phoenix_lime", "panini_phoenix_memo", "panini_phoenix_orange", "panini_phoenix_patch", "panini_phoenix_pink", "panini_phoenix_purple",     "panini_phoenix_red", "panini_phoenix_silver", "panini_phoenix_tier_1", "panini_phoenix_tier_2", "panini_phoenix_tier_3", "panini_phoenix_triple",     "panini_phoenix_yellow", "panini_pink_black_pandora", "panini_pink_black_pandora_autograph", "panini_pink_black_pandora_autograph_gold", "panini_pink_black_pandora_black", "panini_pink_black_pandora_clearly_authentic",     "panini_pink_black_pandora_dual", "panini_pink_black_pandora_fractured", "panini_pink_black_pandora_fractured_gold", "panini_pink_black_pandora_gold", "panini_pink_black_pandora_matte_refractor", "panini_pink_black_pandora_patch",     "panini_pink_black_pandora_patch_gold", "panini_pink_black_pandora_press_proof", "panini_pink_black_pandora_prizm", "panini_pink_black_pandora_prizm_gold", "panini_pink_black_pandora_prizm_silver", "panini_pink_black_pandora_rated_rookie",     "panini_pink_black_pandora_refractor", "panini_pink_black_pandora_refractor_gold", "panini_pink_black_pandora_silver", "panini_pink_black_pandora_swatch", "panini_pink_black_pandora_swatch_gold", "panini_pink_black_pandora_triple",     "panini_pink_black_pandora_xfractor", "panini_pink_black_pandora_xfractor_gold", "panini_pink_pandora", "panini_pink_pandora_autograph", "panini_pink_pandora_autograph_gold", "panini_pink_pandora_autograph_silver",     "panini_pink_pandora_black", "panini_pink_pandora_clearly_authentic", "panini_pink_pandora_clearly_authentic_gold", "panini_pink_pandora_dual", "panini_pink_pandora_fractured", "panini_pink_pandora_fractured_gold",     "panini_pink_pandora_fractured_silver", "panini_pink_pandora_gold", "panini_pink_pandora_matte_refractor", "panini_pink_pandora_memo", "panini_pink_pandora_patch", "panini_pink_pandora_patch_gold",     "panini_pink_pandora_patch_silver", "panini_pink_pandora_press_proof", "panini_pink_pandora_press_proof_black", "panini_pink_pandora_prizm", "panini_pink_pandora_prizm_black", "panini_pink_pandora_prizm_blue",     "panini_pink_pandora_prizm_gold", "panini_pink_pandora_prizm_red", "panini_pink_pandora_prizm_silver", "panini_pink_pandora_rated_rookie", "panini_pink_pandora_rated_rookie_gold", "panini_pink_pandora_refractor",     "panini_pink_pandora_refractor_gold", "panini_pink_pandora_refractor_silver", "panini_pink_pandora_silver", "panini_pink_pandora_swatch", "panini_pink_pandora_swatch_gold", "panini_pink_pandora_swatch_silver",     "panini_pink_pandora_triple", "panini_pink_pandora_xfractor", "panini_pink_pandora_xfractor_gold", "panini_pink_pandora_xfractor_silver", "panini_prestige", "panini_prestige_aqua",     "panini_prestige_autograph", "panini_prestige_black", "panini_prestige_blue", "panini_prestige_dual", "panini_prestige_gold", "panini_prestige_green",     "panini_prestige_lime", "panini_prestige_memo", "panini_prestige_orange", "panini_prestige_patch", "panini_prestige_pink", "panini_prestige_purple",     "panini_prestige_red", "panini_prestige_silver", "panini_prestige_tier_1", "panini_prestige_tier_2", "panini_prestige_tier_3", "panini_prestige_triple",     "panini_prestige_yellow", "panini_prism", "panini_prism_gold", "panini_prism_silver", "panini_purple_black_pandora", "panini_purple_black_pandora_autograph",     "panini_purple_black_pandora_autograph_gold", "panini_purple_black_pandora_black", "panini_purple_black_pandora_clearly_authentic", "panini_purple_black_pandora_dual", "panini_purple_black_pandora_fractured", "panini_purple_black_pandora_fractured_gold",     "panini_purple_black_pandora_gold", "panini_purple_black_pandora_matte_refractor", "panini_purple_black_pandora_patch", "panini_purple_black_pandora_patch_gold", "panini_purple_black_pandora_press_proof", "panini_purple_black_pandora_prizm",     "panini_purple_black_pandora_prizm_gold", "panini_purple_black_pandora_prizm_silver", "panini_purple_black_pandora_rated_rookie", "panini_purple_black_pandora_refractor", "panini_purple_black_pandora_refractor_gold", "panini_purple_black_pandora_silver",     "panini_purple_black_pandora_swatch", "panini_purple_black_pandora_swatch_gold", "panini_purple_black_pandora_triple", "panini_purple_black_pandora_xfractor", "panini_purple_black_pandora_xfractor_gold", "panini_purple_pandora",     "panini_purple_pandora_autograph", "panini_purple_pandora_autograph_gold", "panini_purple_pandora_autograph_silver", "panini_purple_pandora_black", "panini_purple_pandora_clearly_authentic", "panini_purple_pandora_clearly_authentic_gold",     "panini_purple_pandora_dual", "panini_purple_pandora_fractured", "panini_purple_pandora_fractured_gold", "panini_purple_pandora_fractured_silver", "panini_purple_pandora_gold", "panini_purple_pandora_matte_refractor",     "panini_purple_pandora_memo", "panini_purple_pandora_patch", "panini_purple_pandora_patch_gold", "panini_purple_pandora_patch_silver", "panini_purple_pandora_press_proof", "panini_purple_pandora_press_proof_black",     "panini_purple_pandora_prizm", "panini_purple_pandora_prizm_black", "panini_purple_pandora_prizm_blue", "panini_purple_pandora_prizm_gold", "panini_purple_pandora_prizm_red", "panini_purple_pandora_prizm_silver",     "panini_purple_pandora_rated_rookie", "panini_purple_pandora_rated_rookie_gold", "panini_purple_pandora_refractor", "panini_purple_pandora_refractor_gold", "panini_purple_pandora_refractor_silver", "panini_purple_pandora_silver",     "panini_purple_pandora_swatch", "panini_purple_pandora_swatch_gold", "panini_purple_pandora_swatch_silver", "panini_purple_pandora_triple", "panini_purple_pandora_xfractor", "panini_purple_pandora_xfractor_gold",     "panini_purple_pandora_xfractor_silver", "panini_quantum", "panini_quantum_aqua", "panini_quantum_autograph", "panini_quantum_black", "panini_quantum_blue",     "panini_quantum_dual", "panini_quantum_gold", "panini_quantum_green", "panini_quantum_lime", "panini_quantum_memo", "panini_quantum_orange",     "panini_quantum_patch", "panini_quantum_pink", "panini_quantum_purple", "panini_quantum_red", "panini_quantum_silver", "panini_quantum_tier_1",     "panini_quantum_tier_2", "panini_quantum_tier_3", "panini_quantum_triple", "panini_quantum_yellow", "panini_rarity", "panini_rarity_autograph",     "panini_rarity_black", "panini_rarity_dual", "panini_rarity_gold", "panini_rarity_patch", "panini_rarity_platinum", "panini_rarity_silver",     "panini_red_black_pandora", "panini_red_black_pandora_autograph", "panini_red_black_pandora_autograph_gold", "panini_red_black_pandora_black", "panini_red_black_pandora_clearly_authentic", "panini_red_black_pandora_dual",     "panini_red_black_pandora_fractured", "panini_red_black_pandora_fractured_gold", "panini_red_black_pandora_gold", "panini_red_black_pandora_matte_refractor", "panini_red_black_pandora_patch", "panini_red_black_pandora_patch_gold",     "panini_red_black_pandora_press_proof", "panini_red_black_pandora_prizm", "panini_red_black_pandora_prizm_gold", "panini_red_black_pandora_prizm_silver", "panini_red_black_pandora_rated_rookie", "panini_red_black_pandora_refractor",     "panini_red_black_pandora_refractor_gold", "panini_red_black_pandora_silver", "panini_red_black_pandora_swatch", "panini_red_black_pandora_swatch_gold", "panini_red_black_pandora_triple", "panini_red_black_pandora_xfractor",     "panini_red_black_pandora_xfractor_gold", "panini_red_pandora", "panini_red_pandora_autograph", "panini_red_pandora_autograph_gold", "panini_red_pandora_autograph_silver", "panini_red_pandora_black",     "panini_red_pandora_clearly_authentic", "panini_red_pandora_clearly_authentic_gold", "panini_red_pandora_dual", "panini_red_pandora_fractured", "panini_red_pandora_fractured_gold", "panini_red_pandora_fractured_silver",     "panini_red_pandora_gold", "panini_red_pandora_matte_refractor", "panini_red_pandora_memo", "panini_red_pandora_patch", "panini_red_pandora_patch_gold", "panini_red_pandora_patch_silver",     "panini_red_pandora_press_proof", "panini_red_pandora_press_proof_black", "panini_red_pandora_prizm", "panini_red_pandora_prizm_black", "panini_red_pandora_prizm_blue", "panini_red_pandora_prizm_gold",     "panini_red_pandora_prizm_red", "panini_red_pandora_prizm_silver", "panini_red_pandora_rated_rookie", "panini_red_pandora_rated_rookie_gold", "panini_red_pandora_refractor", "panini_red_pandora_refractor_gold",     "panini_red_pandora_refractor_silver", "panini_red_pandora_silver", "panini_red_pandora_swatch", "panini_red_pandora_swatch_gold", "panini_red_pandora_swatch_silver", "panini_red_pandora_triple",     "panini_red_pandora_xfractor", "panini_red_pandora_xfractor_gold", "panini_red_pandora_xfractor_silver", "panini_revolution", "panini_revolution_aqua", "panini_revolution_autograph",     "panini_revolution_black", "panini_revolution_blue", "panini_revolution_dual", "panini_revolution_gold", "panini_revolution_green", "panini_revolution_lime",     "panini_revolution_memo", "panini_revolution_orange", "panini_revolution_patch", "panini_revolution_pink", "panini_revolution_purple", "panini_revolution_red",     "panini_revolution_silver", "panini_revolution_tier_1", "panini_revolution_tier_2", "panini_revolution_tier_3", "panini_revolution_triple", "panini_revolution_yellow",     "panini_rookies_kings", "panini_rookies_kings_autograph", "panini_rookies_kings_black", "panini_rookies_kings_dual", "panini_rookies_kings_gold", "panini_rookies_kings_patch",     "panini_rookies_kings_refractor", "panini_rookies_kings_silver", "panini_select", "panini_select_aqua", "panini_select_autograph", "panini_select_black",     "panini_select_blue", "panini_select_clearly_authentic", "panini_select_clearly_authentic_gold", "panini_select_concourse", "panini_select_concourse_black", "panini_select_concourse_blue",     "panini_select_concourse_gold", "panini_select_concourse_red", "panini_select_concourse_refractor", "panini_select_concourse_silver", "panini_select_concourse_xfractor", "panini_select_dragon_scale",     "panini_select_dragon_scale_black", "panini_select_dragon_scale_blue", "panini_select_dragon_scale_gold", "panini_select_dragon_scale_green", "panini_select_dragon_scale_purple", "panini_select_dragon_scale_red",     "panini_select_dragon_scale_silver", "panini_select_dual", "panini_select_fractured", "panini_select_fractured_gold", "panini_select_fractured_silver", "panini_select_gold",     "panini_select_green", "panini_select_lime", "panini_select_memo", "panini_select_orange", "panini_select_patch", "panini_select_pink",     "panini_select_press_proof", "panini_select_press_proof_black", "panini_select_prizm", "panini_select_prizm_black", "panini_select_prizm_blue", "panini_select_prizm_gold",     "panini_select_prizm_red", "panini_select_prizm_silver", "panini_select_purple", "panini_select_rated_rookie", "panini_select_rated_rookie_gold", "panini_select_rated_rookie_silver",     "panini_select_red", "panini_select_refractor", "panini_select_silver", "panini_select_swatch", "panini_select_swatch_gold", "panini_select_swatch_silver",     "panini_select_tie_dye", "panini_select_tie_dye_black", "panini_select_tie_dye_gold", "panini_select_tie_dye_rainbow", "panini_select_tie_dye_silver", "panini_select_tier_1",     "panini_select_tier_2", "panini_select_tier_3", "panini_select_triple", "panini_select_xfractor", "panini_select_xfractor_gold", "panini_select_yellow",     "panini_select_zebra", "panini_select_zebra_black", "panini_select_zebra_blue", "panini_select_zebra_gold", "panini_select_zebra_green", "panini_select_zebra_red",     "panini_select_zebra_silver", "panini_shattered", "panini_shattered_gold", "panini_shattered_silver", "panini_silver_black_pandora", "panini_silver_black_pandora_autograph",     "panini_silver_black_pandora_autograph_gold", "panini_silver_black_pandora_black", "panini_silver_black_pandora_clearly_authentic", "panini_silver_black_pandora_dual", "panini_silver_black_pandora_fractured", "panini_silver_black_pandora_fractured_gold",     "panini_silver_black_pandora_gold", "panini_silver_black_pandora_matte_refractor", "panini_silver_black_pandora_patch", "panini_silver_black_pandora_patch_gold", "panini_silver_black_pandora_press_proof", "panini_silver_black_pandora_prizm",     "panini_silver_black_pandora_prizm_gold", "panini_silver_black_pandora_prizm_silver", "panini_silver_black_pandora_rated_rookie", "panini_silver_black_pandora_refractor", "panini_silver_black_pandora_refractor_gold", "panini_silver_black_pandora_silver",     "panini_silver_black_pandora_swatch", "panini_silver_black_pandora_swatch_gold", "panini_silver_black_pandora_triple", "panini_silver_black_pandora_xfractor", "panini_silver_black_pandora_xfractor_gold", "panini_silver_pandora",     "panini_silver_pandora_autograph", "panini_silver_pandora_autograph_gold", "panini_silver_pandora_autograph_silver", "panini_silver_pandora_black", "panini_silver_pandora_clearly_authentic", "panini_silver_pandora_clearly_authentic_gold",     "panini_silver_pandora_dual", "panini_silver_pandora_fractured", "panini_silver_pandora_fractured_gold", "panini_silver_pandora_fractured_silver", "panini_silver_pandora_gold", "panini_silver_pandora_matte_refractor",     "panini_silver_pandora_memo", "panini_silver_pandora_patch", "panini_silver_pandora_patch_gold", "panini_silver_pandora_patch_silver", "panini_silver_pandora_press_proof", "panini_silver_pandora_press_proof_black",     "panini_silver_pandora_prizm", "panini_silver_pandora_prizm_black", "panini_silver_pandora_prizm_blue", "panini_silver_pandora_prizm_gold", "panini_silver_pandora_prizm_red", "panini_silver_pandora_prizm_silver",     "panini_silver_pandora_rated_rookie", "panini_silver_pandora_rated_rookie_gold", "panini_silver_pandora_refractor", "panini_silver_pandora_refractor_gold", "panini_silver_pandora_refractor_silver", "panini_silver_pandora_silver",     "panini_silver_pandora_swatch", "panini_silver_pandora_swatch_gold", "panini_silver_pandora_swatch_silver", "panini_silver_pandora_triple", "panini_silver_pandora_xfractor", "panini_silver_pandora_xfractor_gold",     "panini_silver_pandora_xfractor_silver", "panini_silver_refractor", "panini_spectra", "panini_spectra_aqua", "panini_spectra_autograph", "panini_spectra_black",     "panini_spectra_blue", "panini_spectra_dual", "panini_spectra_gold", "panini_spectra_green", "panini_spectra_lime", "panini_spectra_memo",     "panini_spectra_orange", "panini_spectra_patch", "panini_spectra_pink", "panini_spectra_purple", "panini_spectra_red", "panini_spectra_silver",     "panini_spectra_tier_1", "panini_spectra_tier_2", "panini_spectra_tier_3", "panini_spectra_triple", "panini_spectra_yellow", "panini_starburst",     "panini_starburst_autograph", "panini_starburst_black", "panini_starburst_gold", "panini_starburst_refractor", "panini_starburst_silver", "panini_threads",     "panini_threads_aqua", "panini_threads_autograph", "panini_threads_black", "panini_threads_blue", "panini_threads_dual", "panini_threads_gold",     "panini_threads_green", "panini_threads_lime", "panini_threads_memo", "panini_threads_orange", "panini_threads_patch", "panini_threads_pink",     "panini_threads_prime", "panini_threads_prime_aqua", "panini_threads_prime_autograph", "panini_threads_prime_black", "panini_threads_prime_blue", "panini_threads_prime_dual",     "panini_threads_prime_gold", "panini_threads_prime_green", "panini_threads_prime_lime", "panini_threads_prime_memo", "panini_threads_prime_orange", "panini_threads_prime_patch",     "panini_threads_prime_pink", "panini_threads_prime_purple", "panini_threads_prime_red", "panini_threads_prime_silver", "panini_threads_prime_tier_1", "panini_threads_prime_tier_2",     "panini_threads_prime_tier_3", "panini_threads_prime_triple", "panini_threads_prime_yellow", "panini_threads_purple", "panini_threads_red", "panini_threads_silver",     "panini_threads_tier_1", "panini_threads_tier_2", "panini_threads_tier_3", "panini_threads_triple", "panini_threads_triple_aqua", "panini_threads_triple_autograph",     "panini_threads_triple_black", "panini_threads_triple_blue", "panini_threads_triple_dual", "panini_threads_triple_gold", "panini_threads_triple_green", "panini_threads_triple_lime",     "panini_threads_triple_memo", "panini_threads_triple_orange", "panini_threads_triple_patch", "panini_threads_triple_pink", "panini_threads_triple_purple", "panini_threads_triple_red",     "panini_threads_triple_silver", "panini_threads_triple_tier_1", "panini_threads_triple_tier_2", "panini_threads_triple_tier_3", "panini_threads_triple_triple", "panini_threads_triple_yellow",     "panini_threads_yellow", "panini_yellow_black_pandora", "panini_yellow_black_pandora_autograph", "panini_yellow_black_pandora_autograph_gold", "panini_yellow_black_pandora_black", "panini_yellow_black_pandora_clearly_authentic",     "panini_yellow_black_pandora_dual", "panini_yellow_black_pandora_fractured", "panini_yellow_black_pandora_fractured_gold", "panini_yellow_black_pandora_gold", "panini_yellow_black_pandora_matte_refractor", "panini_yellow_black_pandora_patch",     "panini_yellow_black_pandora_patch_gold", "panini_yellow_black_pandora_press_proof", "panini_yellow_black_pandora_prizm", "panini_yellow_black_pandora_prizm_gold", "panini_yellow_black_pandora_prizm_silver", "panini_yellow_black_pandora_rated_rookie",     "panini_yellow_black_pandora_refractor", "panini_yellow_black_pandora_refractor_gold", "panini_yellow_black_pandora_silver", "panini_yellow_black_pandora_swatch", "panini_yellow_black_pandora_swatch_gold", "panini_yellow_black_pandora_triple",     "panini_yellow_black_pandora_xfractor", "panini_yellow_black_pandora_xfractor_gold", "panini_yellow_pandora", "panini_yellow_pandora_autograph", "panini_yellow_pandora_autograph_gold", "panini_yellow_pandora_autograph_silver",     "panini_yellow_pandora_black", "panini_yellow_pandora_clearly_authentic", "panini_yellow_pandora_clearly_authentic_gold", "panini_yellow_pandora_dual", "panini_yellow_pandora_fractured", "panini_yellow_pandora_fractured_gold",     "panini_yellow_pandora_fractured_silver", "panini_yellow_pandora_gold", "panini_yellow_pandora_matte_refractor", "panini_yellow_pandora_memo", "panini_yellow_pandora_patch", "panini_yellow_pandora_patch_gold",     "panini_yellow_pandora_patch_silver", "panini_yellow_pandora_press_proof", "panini_yellow_pandora_press_proof_black", "panini_yellow_pandora_prizm", "panini_yellow_pandora_prizm_black", "panini_yellow_pandora_prizm_blue",     "panini_yellow_pandora_prizm_gold", "panini_yellow_pandora_prizm_red", "panini_yellow_pandora_prizm_silver", "panini_yellow_pandora_rated_rookie", "panini_yellow_pandora_rated_rookie_gold", "panini_yellow_pandora_refractor",     "panini_yellow_pandora_refractor_gold", "panini_yellow_pandora_refractor_silver", "panini_yellow_pandora_silver", "panini_yellow_pandora_swatch", "panini_yellow_pandora_swatch_gold", "panini_yellow_pandora_swatch_silver",     "panini_yellow_pandora_triple", "panini_yellow_pandora_xfractor", "panini_yellow_pandora_xfractor_gold", "panini_yellow_pandora_xfractor_silver", "patch_numbered", "patch_numbered_gold",     "patch_numbered_silver", "pearl_finish", "pinnacle", "pinnacle_gold", "pinnacle_silver", "platinum_black",     "platinum_edition", "platinum_foil", "platinum_gold", "platinum_numbered", "platinum_silver", "pokemon_151",     "pokemon_151_1st_edition", "pokemon_151_collector_edition", "pokemon_151_holo", "pokemon_151_non_holo", "pokemon_151_reverse_holo", "pokemon_151_shadowless",     "pokemon_151_tournament", "pokemon_151_unlimited", "pokemon_aquapolis", "pokemon_aquapolis_1st_edition", "pokemon_aquapolis_collector_edition", "pokemon_aquapolis_holo",     "pokemon_aquapolis_non_holo", "pokemon_aquapolis_reverse_holo", "pokemon_aquapolis_shadowless", "pokemon_aquapolis_tournament", "pokemon_aquapolis_unlimited", "pokemon_arceus",     "pokemon_arceus_1st_edition", "pokemon_arceus_collector_edition", "pokemon_arceus_holo", "pokemon_arceus_non_holo", "pokemon_arceus_reverse_holo", "pokemon_arceus_shadowless",     "pokemon_arceus_tournament", "pokemon_arceus_unlimited", "pokemon_astral_radiance", "pokemon_astral_radiance_1st_edition", "pokemon_astral_radiance_collector_edition", "pokemon_astral_radiance_holo",     "pokemon_astral_radiance_non_holo", "pokemon_astral_radiance_reverse_holo", "pokemon_astral_radiance_shadowless", "pokemon_astral_radiance_tournament", "pokemon_astral_radiance_unlimited", "pokemon_base_set",     "pokemon_base_set_1st_edition", "pokemon_base_set_anniversary", "pokemon_base_set_anniversary_1st_edition", "pokemon_base_set_anniversary_collector_edition", "pokemon_base_set_anniversary_holo", "pokemon_base_set_anniversary_non_holo",     "pokemon_base_set_anniversary_reverse_holo", "pokemon_base_set_anniversary_shadowless", "pokemon_base_set_anniversary_tournament", "pokemon_base_set_anniversary_unlimited", "pokemon_base_set_collector_edition", "pokemon_base_set_holo",     "pokemon_base_set_non_holo", "pokemon_base_set_reverse_holo", "pokemon_base_set_shadowless", "pokemon_base_set_shadowless_1st_edition", "pokemon_base_set_shadowless_collector_edition", "pokemon_base_set_shadowless_holo",     "pokemon_base_set_shadowless_non_holo", "pokemon_base_set_shadowless_reverse_holo", "pokemon_base_set_shadowless_shadowless", "pokemon_base_set_shadowless_tournament", "pokemon_base_set_shadowless_unlimited", "pokemon_base_set_tournament",     "pokemon_base_set_unlimited", "pokemon_base_set_unlimited_1st_edition", "pokemon_base_set_unlimited_collector_edition", "pokemon_base_set_unlimited_holo", "pokemon_base_set_unlimited_non_holo", "pokemon_base_set_unlimited_reverse_holo",     "pokemon_base_set_unlimited_shadowless", "pokemon_base_set_unlimited_tournament", "pokemon_base_set_unlimited_unlimited", "pokemon_battle_styles", "pokemon_battle_styles_1st_edition", "pokemon_battle_styles_collector_edition",     "pokemon_battle_styles_holo", "pokemon_battle_styles_non_holo", "pokemon_battle_styles_reverse_holo", "pokemon_battle_styles_shadowless", "pokemon_battle_styles_tournament", "pokemon_battle_styles_unlimited",     "pokemon_black_white", "pokemon_black_white_1st_edition", "pokemon_black_white_collector_edition", "pokemon_black_white_holo", "pokemon_black_white_non_holo", "pokemon_black_white_reverse_holo",     "pokemon_black_white_shadowless", "pokemon_black_white_tournament", "pokemon_black_white_unlimited", "pokemon_breakpoint", "pokemon_breakpoint_1st_edition", "pokemon_breakpoint_collector_edition",     "pokemon_breakpoint_holo", "pokemon_breakpoint_non_holo", "pokemon_breakpoint_reverse_holo", "pokemon_breakpoint_shadowless", "pokemon_breakpoint_tournament", "pokemon_breakpoint_unlimited",     "pokemon_breakthrough", "pokemon_breakthrough_1st_edition", "pokemon_breakthrough_collector_edition", "pokemon_breakthrough_holo", "pokemon_breakthrough_non_holo", "pokemon_breakthrough_reverse_holo",     "pokemon_breakthrough_shadowless", "pokemon_breakthrough_tournament", "pokemon_breakthrough_unlimited", "pokemon_brilliant_stars", "pokemon_brilliant_stars_1st_edition", "pokemon_brilliant_stars_collector_edition",     "pokemon_brilliant_stars_holo", "pokemon_brilliant_stars_non_holo", "pokemon_brilliant_stars_reverse_holo", "pokemon_brilliant_stars_shadowless", "pokemon_brilliant_stars_tournament", "pokemon_brilliant_stars_unlimited",     "pokemon_burning_shadows", "pokemon_burning_shadows_1st_edition", "pokemon_burning_shadows_collector_edition", "pokemon_burning_shadows_holo", "pokemon_burning_shadows_non_holo", "pokemon_burning_shadows_reverse_holo",     "pokemon_burning_shadows_shadowless", "pokemon_burning_shadows_tournament", "pokemon_burning_shadows_unlimited", "pokemon_celebrations", "pokemon_celebrations_1st_edition", "pokemon_celebrations_collector_edition",     "pokemon_celebrations_holo", "pokemon_celebrations_non_holo", "pokemon_celebrations_reverse_holo", "pokemon_celebrations_shadowless", "pokemon_celebrations_tournament", "pokemon_celebrations_unlimited",     "pokemon_celestial_storm", "pokemon_celestial_storm_1st_edition", "pokemon_celestial_storm_collector_edition", "pokemon_celestial_storm_holo", "pokemon_celestial_storm_non_holo", "pokemon_celestial_storm_reverse_holo",     "pokemon_celestial_storm_shadowless", "pokemon_celestial_storm_tournament", "pokemon_celestial_storm_unlimited", "pokemon_champions_path", "pokemon_champions_path_1st_edition", "pokemon_champions_path_collector_edition",     "pokemon_champions_path_holo", "pokemon_champions_path_non_holo", "pokemon_champions_path_reverse_holo", "pokemon_champions_path_shadowless", "pokemon_champions_path_tournament", "pokemon_champions_path_unlimited",     "pokemon_chilling_reign", "pokemon_chilling_reign_1st_edition", "pokemon_chilling_reign_collector_edition", "pokemon_chilling_reign_holo", "pokemon_chilling_reign_non_holo", "pokemon_chilling_reign_reverse_holo",     "pokemon_chilling_reign_shadowless", "pokemon_chilling_reign_tournament", "pokemon_chilling_reign_unlimited", "pokemon_crimson_invasion", "pokemon_crimson_invasion_1st_edition", "pokemon_crimson_invasion_collector_edition",     "pokemon_crimson_invasion_holo", "pokemon_crimson_invasion_non_holo", "pokemon_crimson_invasion_reverse_holo", "pokemon_crimson_invasion_shadowless", "pokemon_crimson_invasion_tournament", "pokemon_crimson_invasion_unlimited",     "pokemon_darkness_ablaze", "pokemon_darkness_ablaze_1st_edition", "pokemon_darkness_ablaze_collector_edition", "pokemon_darkness_ablaze_holo", "pokemon_darkness_ablaze_non_holo", "pokemon_darkness_ablaze_reverse_holo",     "pokemon_darkness_ablaze_shadowless", "pokemon_darkness_ablaze_tournament", "pokemon_darkness_ablaze_unlimited", "pokemon_diamond_pearl", "pokemon_diamond_pearl_1st_edition", "pokemon_diamond_pearl_collector_edition",     "pokemon_diamond_pearl_holo", "pokemon_diamond_pearl_non_holo", "pokemon_diamond_pearl_reverse_holo", "pokemon_diamond_pearl_shadowless", "pokemon_diamond_pearl_tournament", "pokemon_diamond_pearl_unlimited",     "pokemon_emerald", "pokemon_emerald_1st_edition", "pokemon_emerald_collector_edition", "pokemon_emerald_holo", "pokemon_emerald_non_holo", "pokemon_emerald_reverse_holo",     "pokemon_emerald_shadowless", "pokemon_emerald_tournament", "pokemon_emerald_unlimited", "pokemon_emerging_powers", "pokemon_emerging_powers_1st_edition", "pokemon_emerging_powers_collector_edition",     "pokemon_emerging_powers_holo", "pokemon_emerging_powers_non_holo", "pokemon_emerging_powers_reverse_holo", "pokemon_emerging_powers_shadowless", "pokemon_emerging_powers_tournament", "pokemon_emerging_powers_unlimited",     "pokemon_evolution", "pokemon_evolution_1st_edition", "pokemon_evolution_collector_edition", "pokemon_evolution_holo", "pokemon_evolution_non_holo", "pokemon_evolution_reverse_holo",     "pokemon_evolution_shadowless", "pokemon_evolution_tournament", "pokemon_evolution_unlimited", "pokemon_evolving_skies", "pokemon_evolving_skies_1st_edition", "pokemon_evolving_skies_collector_edition",     "pokemon_evolving_skies_holo", "pokemon_evolving_skies_non_holo", "pokemon_evolving_skies_reverse_holo", "pokemon_evolving_skies_shadowless", "pokemon_evolving_skies_tournament", "pokemon_evolving_skies_unlimited",     "pokemon_expedition", "pokemon_expedition_1st_edition", "pokemon_expedition_collector_edition", "pokemon_expedition_holo", "pokemon_expedition_non_holo", "pokemon_expedition_reverse_holo",     "pokemon_expedition_shadowless", "pokemon_expedition_tournament", "pokemon_expedition_unlimited", "pokemon_fire_red_leaf_green", "pokemon_fire_red_leaf_green_1st_edition", "pokemon_fire_red_leaf_green_collector_edition",     "pokemon_fire_red_leaf_green_holo", "pokemon_fire_red_leaf_green_non_holo", "pokemon_fire_red_leaf_green_reverse_holo", "pokemon_fire_red_leaf_green_shadowless", "pokemon_fire_red_leaf_green_tournament", "pokemon_fire_red_leaf_green_unlimited",     "pokemon_flashfire", "pokemon_flashfire_1st_edition", "pokemon_flashfire_collector_edition", "pokemon_flashfire_holo", "pokemon_flashfire_non_holo", "pokemon_flashfire_reverse_holo",     "pokemon_flashfire_shadowless", "pokemon_flashfire_tournament", "pokemon_flashfire_unlimited", "pokemon_forbidden_light", "pokemon_forbidden_light_1st_edition", "pokemon_forbidden_light_collector_edition",     "pokemon_forbidden_light_holo", "pokemon_forbidden_light_non_holo", "pokemon_forbidden_light_reverse_holo", "pokemon_forbidden_light_shadowless", "pokemon_forbidden_light_tournament", "pokemon_forbidden_light_unlimited",     "pokemon_fossil", "pokemon_fossil_1st_edition", "pokemon_fossil_collector_edition", "pokemon_fossil_holo", "pokemon_fossil_non_holo", "pokemon_fossil_reverse_holo",     "pokemon_fossil_shadowless", "pokemon_fossil_tournament", "pokemon_fossil_unlimited", "pokemon_furious_fists", "pokemon_furious_fists_1st_edition", "pokemon_furious_fists_collector_edition",     "pokemon_furious_fists_holo", "pokemon_furious_fists_non_holo", "pokemon_furious_fists_reverse_holo", "pokemon_furious_fists_shadowless", "pokemon_furious_fists_tournament", "pokemon_furious_fists_unlimited",     "pokemon_fusion_strike", "pokemon_fusion_strike_1st_edition", "pokemon_fusion_strike_collector_edition", "pokemon_fusion_strike_holo", "pokemon_fusion_strike_non_holo", "pokemon_fusion_strike_reverse_holo",     "pokemon_fusion_strike_shadowless", "pokemon_fusion_strike_tournament", "pokemon_fusion_strike_unlimited", "pokemon_generations", "pokemon_generations_1st_edition", "pokemon_generations_collector_edition",     "pokemon_generations_holo", "pokemon_generations_non_holo", "pokemon_generations_reverse_holo", "pokemon_generations_shadowless", "pokemon_generations_tournament", "pokemon_generations_unlimited",     "pokemon_guardians_rising", "pokemon_guardians_rising_1st_edition", "pokemon_guardians_rising_collector_edition", "pokemon_guardians_rising_holo", "pokemon_guardians_rising_non_holo", "pokemon_guardians_rising_reverse_holo",     "pokemon_guardians_rising_shadowless", "pokemon_guardians_rising_tournament", "pokemon_guardians_rising_unlimited", "pokemon_heartgold_soulsilver", "pokemon_heartgold_soulsilver_1st_edition", "pokemon_heartgold_soulsilver_collector_edition",     "pokemon_heartgold_soulsilver_holo", "pokemon_heartgold_soulsilver_non_holo", "pokemon_heartgold_soulsilver_reverse_holo", "pokemon_heartgold_soulsilver_shadowless", "pokemon_heartgold_soulsilver_tournament", "pokemon_heartgold_soulsilver_unlimited",     "pokemon_hidden_fates", "pokemon_hidden_fates_1st_edition", "pokemon_hidden_fates_collector_edition", "pokemon_hidden_fates_holo", "pokemon_hidden_fates_non_holo", "pokemon_hidden_fates_reverse_holo",     "pokemon_hidden_fates_shadowless", "pokemon_hidden_fates_tournament", "pokemon_hidden_fates_unlimited", "pokemon_jungle", "pokemon_jungle_1st_edition", "pokemon_jungle_collector_edition",     "pokemon_jungle_holo", "pokemon_jungle_non_holo", "pokemon_jungle_reverse_holo", "pokemon_jungle_shadowless", "pokemon_jungle_tournament", "pokemon_jungle_unlimited",     "pokemon_legends_awakened", "pokemon_legends_awakened_1st_edition", "pokemon_legends_awakened_collector_edition", "pokemon_legends_awakened_holo", "pokemon_legends_awakened_non_holo", "pokemon_legends_awakened_reverse_holo",     "pokemon_legends_awakened_shadowless", "pokemon_legends_awakened_tournament", "pokemon_legends_awakened_unlimited", "pokemon_lost_thunder", "pokemon_lost_thunder_1st_edition", "pokemon_lost_thunder_collector_edition",     "pokemon_lost_thunder_holo", "pokemon_lost_thunder_non_holo", "pokemon_lost_thunder_reverse_holo", "pokemon_lost_thunder_shadowless", "pokemon_lost_thunder_tournament", "pokemon_lost_thunder_unlimited",     "pokemon_majestic_dawn", "pokemon_majestic_dawn_1st_edition", "pokemon_majestic_dawn_collector_edition", "pokemon_majestic_dawn_holo", "pokemon_majestic_dawn_non_holo", "pokemon_majestic_dawn_reverse_holo",     "pokemon_majestic_dawn_shadowless", "pokemon_majestic_dawn_tournament", "pokemon_majestic_dawn_unlimited", "pokemon_mysterious_treasures", "pokemon_mysterious_treasures_1st_edition", "pokemon_mysterious_treasures_collector_edition",     "pokemon_mysterious_treasures_holo", "pokemon_mysterious_treasures_non_holo", "pokemon_mysterious_treasures_reverse_holo", "pokemon_mysterious_treasures_shadowless", "pokemon_mysterious_treasures_tournament", "pokemon_mysterious_treasures_unlimited",     "pokemon_neo_destiny", "pokemon_neo_destiny_1st_edition", "pokemon_neo_destiny_collector_edition", "pokemon_neo_destiny_holo", "pokemon_neo_destiny_non_holo", "pokemon_neo_destiny_reverse_holo",     "pokemon_neo_destiny_shadowless", "pokemon_neo_destiny_tournament", "pokemon_neo_destiny_unlimited", "pokemon_neo_discovery", "pokemon_neo_discovery_1st_edition", "pokemon_neo_discovery_collector_edition",     "pokemon_neo_discovery_holo", "pokemon_neo_discovery_non_holo", "pokemon_neo_discovery_reverse_holo", "pokemon_neo_discovery_shadowless", "pokemon_neo_discovery_tournament", "pokemon_neo_discovery_unlimited",     "pokemon_neo_genesis", "pokemon_neo_genesis_1st_edition", "pokemon_neo_genesis_collector_edition", "pokemon_neo_genesis_holo", "pokemon_neo_genesis_non_holo", "pokemon_neo_genesis_reverse_holo",     "pokemon_neo_genesis_shadowless", "pokemon_neo_genesis_tournament", "pokemon_neo_genesis_unlimited", "pokemon_neo_revelation", "pokemon_neo_revelation_1st_edition", "pokemon_neo_revelation_collector_edition",     "pokemon_neo_revelation_holo", "pokemon_neo_revelation_non_holo", "pokemon_neo_revelation_reverse_holo", "pokemon_neo_revelation_shadowless", "pokemon_neo_revelation_tournament", "pokemon_neo_revelation_unlimited",     "pokemon_next", "pokemon_next_1st_edition", "pokemon_next_collector_edition", "pokemon_next_holo", "pokemon_next_non_holo", "pokemon_next_reverse_holo",     "pokemon_next_shadowless", "pokemon_next_tournament", "pokemon_next_unlimited", "pokemon_noble_victories", "pokemon_noble_victories_1st_edition", "pokemon_noble_victories_collector_edition",     "pokemon_noble_victories_holo", "pokemon_noble_victories_non_holo", "pokemon_noble_victories_reverse_holo", "pokemon_noble_victories_shadowless", "pokemon_noble_victories_tournament", "pokemon_noble_victories_unlimited",     "pokemon_obsidian_flames", "pokemon_obsidian_flames_1st_edition", "pokemon_obsidian_flames_collector_edition", "pokemon_obsidian_flames_holo", "pokemon_obsidian_flames_non_holo", "pokemon_obsidian_flames_reverse_holo",     "pokemon_obsidian_flames_shadowless", "pokemon_obsidian_flames_tournament", "pokemon_obsidian_flames_unlimited", "pokemon_paldea_evolved", "pokemon_paldea_evolved_1st_edition", "pokemon_paldea_evolved_collector_edition",     "pokemon_paldea_evolved_holo", "pokemon_paldea_evolved_non_holo", "pokemon_paldea_evolved_reverse_holo", "pokemon_paldea_evolved_shadowless", "pokemon_paldea_evolved_tournament", "pokemon_paldea_evolved_unlimited",     "pokemon_paldean_fates", "pokemon_paldean_fates_1st_edition", "pokemon_paldean_fates_collector_edition", "pokemon_paldean_fates_holo", "pokemon_paldean_fates_non_holo", "pokemon_paldean_fates_reverse_holo",     "pokemon_paldean_fates_shadowless", "pokemon_paldean_fates_tournament", "pokemon_paldean_fates_unlimited", "pokemon_phantom_forces", "pokemon_phantom_forces_1st_edition", "pokemon_phantom_forces_collector_edition",     "pokemon_phantom_forces_holo", "pokemon_phantom_forces_non_holo", "pokemon_phantom_forces_reverse_holo", "pokemon_phantom_forces_shadowless", "pokemon_phantom_forces_tournament", "pokemon_phantom_forces_unlimited",     "pokemon_power_keepers", "pokemon_power_keepers_1st_edition", "pokemon_power_keepers_collector_edition", "pokemon_power_keepers_holo", "pokemon_power_keepers_non_holo", "pokemon_power_keepers_reverse_holo",     "pokemon_power_keepers_shadowless", "pokemon_power_keepers_tournament", "pokemon_power_keepers_unlimited", "pokemon_rebel_clash", "pokemon_rebel_clash_1st_edition", "pokemon_rebel_clash_collector_edition",     "pokemon_rebel_clash_holo", "pokemon_rebel_clash_non_holo", "pokemon_rebel_clash_reverse_holo", "pokemon_rebel_clash_shadowless", "pokemon_rebel_clash_tournament", "pokemon_rebel_clash_unlimited",     "pokemon_rising_rivals", "pokemon_rising_rivals_1st_edition", "pokemon_rising_rivals_collector_edition", "pokemon_rising_rivals_holo", "pokemon_rising_rivals_non_holo", "pokemon_rising_rivals_reverse_holo",     "pokemon_rising_rivals_shadowless", "pokemon_rising_rivals_tournament", "pokemon_rising_rivals_unlimited", "pokemon_ruby_sapphire", "pokemon_ruby_sapphire_1st_edition", "pokemon_ruby_sapphire_collector_edition",     "pokemon_ruby_sapphire_holo", "pokemon_ruby_sapphire_non_holo", "pokemon_ruby_sapphire_reverse_holo", "pokemon_ruby_sapphire_shadowless", "pokemon_ruby_sapphire_tournament", "pokemon_ruby_sapphire_unlimited",     "pokemon_sandstorm", "pokemon_sandstorm_1st_edition", "pokemon_sandstorm_collector_edition", "pokemon_sandstorm_holo", "pokemon_sandstorm_non_holo", "pokemon_sandstorm_reverse_holo",     "pokemon_sandstorm_shadowless", "pokemon_sandstorm_tournament", "pokemon_sandstorm_unlimited", "pokemon_scarlet_violet", "pokemon_scarlet_violet_1st_edition", "pokemon_scarlet_violet_collector_edition",     "pokemon_scarlet_violet_holo", "pokemon_scarlet_violet_non_holo", "pokemon_scarlet_violet_reverse_holo", "pokemon_scarlet_violet_shadowless", "pokemon_scarlet_violet_tournament", "pokemon_scarlet_violet_unlimited",     "pokemon_secret_wonders", "pokemon_secret_wonders_1st_edition", "pokemon_secret_wonders_collector_edition", "pokemon_secret_wonders_holo", "pokemon_secret_wonders_non_holo", "pokemon_secret_wonders_reverse_holo",     "pokemon_secret_wonders_shadowless", "pokemon_secret_wonders_tournament", "pokemon_secret_wonders_unlimited", "pokemon_shining_fates", "pokemon_shining_fates_1st_edition", "pokemon_shining_fates_collector_edition",     "pokemon_shining_fates_holo", "pokemon_shining_fates_non_holo", "pokemon_shining_fates_reverse_holo", "pokemon_shining_fates_shadowless", "pokemon_shining_fates_tournament", "pokemon_shining_fates_unlimited",     "pokemon_skyridge", "pokemon_skyridge_1st_edition", "pokemon_skyridge_collector_edition", "pokemon_skyridge_holo", "pokemon_skyridge_non_holo", "pokemon_skyridge_reverse_holo",     "pokemon_skyridge_shadowless", "pokemon_skyridge_tournament", "pokemon_skyridge_unlimited", "pokemon_steam_siege", "pokemon_steam_siege_1st_edition", "pokemon_steam_siege_collector_edition",     "pokemon_steam_siege_holo", "pokemon_steam_siege_non_holo", "pokemon_steam_siege_reverse_holo", "pokemon_steam_siege_shadowless", "pokemon_steam_siege_tournament", "pokemon_steam_siege_unlimited",     "pokemon_sun_moon", "pokemon_sun_moon_1st_edition", "pokemon_sun_moon_collector_edition", "pokemon_sun_moon_holo", "pokemon_sun_moon_non_holo", "pokemon_sun_moon_reverse_holo",     "pokemon_sun_moon_shadowless", "pokemon_sun_moon_tournament", "pokemon_sun_moon_unlimited", "pokemon_supreme_victors", "pokemon_supreme_victors_1st_edition", "pokemon_supreme_victors_collector_edition",     "pokemon_supreme_victors_holo", "pokemon_supreme_victors_non_holo", "pokemon_supreme_victors_reverse_holo", "pokemon_supreme_victors_shadowless", "pokemon_supreme_victors_tournament", "pokemon_supreme_victors_unlimited",     "pokemon_sword_shield", "pokemon_sword_shield_1st_edition", "pokemon_sword_shield_collector_edition", "pokemon_sword_shield_holo", "pokemon_sword_shield_non_holo", "pokemon_sword_shield_reverse_holo",     "pokemon_sword_shield_shadowless", "pokemon_sword_shield_tournament", "pokemon_sword_shield_unlimited", "pokemon_team_up", "pokemon_team_up_1st_edition", "pokemon_team_up_collector_edition",     "pokemon_team_up_holo", "pokemon_team_up_non_holo", "pokemon_team_up_reverse_holo", "pokemon_team_up_shadowless", "pokemon_team_up_tournament", "pokemon_team_up_unlimited",     "pokemon_ultra_prism", "pokemon_ultra_prism_1st_edition", "pokemon_ultra_prism_collector_edition", "pokemon_ultra_prism_holo", "pokemon_ultra_prism_non_holo", "pokemon_ultra_prism_reverse_holo",     "pokemon_ultra_prism_shadowless", "pokemon_ultra_prism_tournament", "pokemon_ultra_prism_unlimited", "pokemon_undaunted", "pokemon_undaunted_1st_edition", "pokemon_undaunted_collector_edition",     "pokemon_undaunted_holo", "pokemon_undaunted_non_holo", "pokemon_undaunted_reverse_holo", "pokemon_undaunted_shadowless", "pokemon_undaunted_tournament", "pokemon_undaunted_unlimited",     "pokemon_unhinged", "pokemon_unhinged_1st_edition", "pokemon_unhinged_collector_edition", "pokemon_unhinged_holo", "pokemon_unhinged_non_holo", "pokemon_unhinged_reverse_holo",     "pokemon_unhinged_shadowless", "pokemon_unhinged_tournament", "pokemon_unhinged_unlimited", "pokemon_unleashed", "pokemon_unleashed_1st_edition", "pokemon_unleashed_collector_edition",     "pokemon_unleashed_holo", "pokemon_unleashed_non_holo", "pokemon_unleashed_reverse_holo", "pokemon_unleashed_shadowless", "pokemon_unleashed_tournament", "pokemon_unleashed_unlimited",     "pokemon_unseen_forces", "pokemon_unseen_forces_1st_edition", "pokemon_unseen_forces_collector_edition", "pokemon_unseen_forces_holo", "pokemon_unseen_forces_non_holo", "pokemon_unseen_forces_reverse_holo",     "pokemon_unseen_forces_shadowless", "pokemon_unseen_forces_tournament", "pokemon_unseen_forces_unlimited", "pokemon_unstable", "pokemon_unstable_1st_edition", "pokemon_unstable_collector_edition",     "pokemon_unstable_holo", "pokemon_unstable_non_holo", "pokemon_unstable_reverse_holo", "pokemon_unstable_shadowless", "pokemon_unstable_tournament", "pokemon_unstable_unlimited",     "pokemon_vivid_voltage", "pokemon_vivid_voltage_1st_edition", "pokemon_vivid_voltage_collector_edition", "pokemon_vivid_voltage_holo", "pokemon_vivid_voltage_non_holo", "pokemon_vivid_voltage_reverse_holo",     "pokemon_vivid_voltage_shadowless", "pokemon_vivid_voltage_tournament", "pokemon_vivid_voltage_unlimited", "pokemon_xy", "pokemon_xy_1st_edition", "pokemon_xy_collector_edition",     "pokemon_xy_holo", "pokemon_xy_non_holo", "pokemon_xy_reverse_holo", "pokemon_xy_shadowless", "pokemon_xy_tournament", "pokemon_xy_unlimited",     "pop_up", "pre_production", "premium_collection", "press_proof_black", "press_proof_gold", "press_proof_silver",     "print_plate", "printer_proof_1_of_1", "printer_proof_1_of_5", "printer_proof_numbered", "printing_plate_cyan", "printing_plate_magenta",     "printing_plate_yellow", "production_1_of_1", "production_1_of_10", "production_1_of_5", "promo", "promo_chrome",     "promo_foil", "promo_matte", "promo_refractor", "promo_standard", "proof", "proof_1_of_1",     "proof_1_of_5", "psa_10", "psa_8", "psa_9", "pulsar", "pulsar_black",     "pulsar_gold", "pulsar_red", "pulsar_silver", "radiance", "radiance_gold", "radiance_silver",     "rainbow_foil", "rainbow_foil_chrome", "rainbow_foil_foil", "rainbow_foil_matte", "rainbow_foil_refractor", "rainbow_foil_standard",     "rainbow_numbered", "raised", "raw", "redemption", "redemption_chrome", "redemption_foil",     "redemption_matte", "redemption_refractor", "redemption_standard", "refractor", "regional_exclusive", "regional_exclusive_chrome",     "regional_exclusive_foil", "regional_exclusive_matte", "regional_exclusive_refractor", "regional_exclusive_standard", "regional_numbered", "reprint_black",     "reprint_gold", "reprint_silver", "retail_exclusive", "retail_exclusive_chrome", "retail_exclusive_foil", "retail_exclusive_matte",     "retail_exclusive_refractor", "retail_exclusive_standard", "retail_numbered", "retro", "retro_excellent", "retro_good",     "retro_mint", "retro_near_mint", "retro_very_good", "rookie", "rookie_autograph", "rookie_patch",     "rookie_patch_autograph", "ruby", "ruby_black", "ruby_chrome", "ruby_edition", "ruby_foil",     "ruby_gold", "ruby_matte", "ruby_numbered", "ruby_refractor", "ruby_silver", "ruby_standard",     "sample", "sapphire", "sapphire_black", "sapphire_chrome", "sapphire_edition", "sapphire_foil",     "sapphire_gold", "sapphire_matte", "sapphire_numbered", "sapphire_refractor", "sapphire_silver", "sapphire_standard",     "satin_finish", "sepia", "serial_1_of_1", "serial_1_of_10", "serial_1_of_100", "serial_1_of_100_gold",     "serial_1_of_100_silver", "serial_1_of_10_gold", "serial_1_of_10_silver", "serial_1_of_15", "serial_1_of_150", "serial_1_of_150_gold",     "serial_1_of_150_silver", "serial_1_of_15_gold", "serial_1_of_15_silver", "serial_1_of_1_gold", "serial_1_of_1_silver", "serial_1_of_2",     "serial_1_of_20", "serial_1_of_200", "serial_1_of_200_gold", "serial_1_of_200_silver", "serial_1_of_20_gold", "serial_1_of_20_silver",     "serial_1_of_249", "serial_1_of_249_gold", "serial_1_of_249_silver", "serial_1_of_25", "serial_1_of_250", "serial_1_of_250_gold",     "serial_1_of_250_silver", "serial_1_of_25_gold", "serial_1_of_25_silver", "serial_1_of_2_gold", "serial_1_of_2_silver", "serial_1_of_3",     "serial_1_of_3_gold", "serial_1_of_3_silver", "serial_1_of_5", "serial_1_of_50", "serial_1_of_500", "serial_1_of_500_gold",     "serial_1_of_500_silver", "serial_1_of_50_gold", "serial_1_of_50_silver", "serial_1_of_5_gold", "serial_1_of_5_silver", "serial_1_of_75",     "serial_1_of_750", "serial_1_of_750_gold", "serial_1_of_750_silver", "serial_1_of_75_gold", "serial_1_of_75_silver", "serial_1_of_99",     "serial_1_of_999", "serial_1_of_999_gold", "serial_1_of_999_silver", "serial_1_of_99_gold", "serial_1_of_99_silver", "serial_numbered",     "serialized", "sgc_10", "shadowless", "shadowless_chrome", "shadowless_foil", "shadowless_matte",     "shadowless_refractor", "shadowless_standard", "shortprint", "shortprint_gold", "shortprint_silver", "signature_edition",     "signature_gold", "signature_silver", "signed_numbered", "signed_numbered_gold", "signed_numbered_silver", "silver",     "silver_chrome", "silver_foil", "silver_matte", "silver_numbered", "silver_refractor", "silver_standard",     "sketch", "sketch_chrome", "sketch_foil", "sketch_matte", "sketch_refractor", "sketch_standard",     "spectrum", "spectrum_black", "spectrum_gold", "spectrum_silver", "spot_uv", "standard",     "super_low_serial", "super_low_serial_gold", "swirl", "swirl_black", "swirl_blue", "swirl_gold",     "swirl_red", "swirl_silver", "swirl_tie_dye", "target_exclusive_gold", "target_exclusive_silver", "target_numbered",     "test_print", "textured", "throne", "throne_gold", "throne_silver", "throwback",     "throwback_excellent", "throwback_good", "throwback_mint", "throwback_near_mint", "throwback_very_good", "tie_dye",     "topps_black_box", "topps_black_box_autograph", "topps_black_box_black", "topps_black_box_blue", "topps_black_box_gold", "topps_black_box_green",     "topps_black_box_orange", "topps_black_box_pink", "topps_black_box_purple", "topps_black_box_red", "topps_black_box_refractor", "topps_black_box_silver",     "topps_black_box_xfractor", "topps_black_box_yellow", "topps_chrome", "topps_chrome_autograph", "topps_chrome_black", "topps_chrome_blue",     "topps_chrome_gold", "topps_chrome_green", "topps_chrome_orange", "topps_chrome_pink", "topps_chrome_purple", "topps_chrome_red",     "topps_chrome_refractor", "topps_chrome_silver", "topps_chrome_xfractor", "topps_chrome_yellow", "topps_clearly_authentic", "topps_clearly_authentic_autograph",     "topps_clearly_authentic_black", "topps_clearly_authentic_blue", "topps_clearly_authentic_gold", "topps_clearly_authentic_green", "topps_clearly_authentic_orange", "topps_clearly_authentic_pink",     "topps_clearly_authentic_purple", "topps_clearly_authentic_red", "topps_clearly_authentic_refractor", "topps_clearly_authentic_silver", "topps_clearly_authentic_xfractor", "topps_clearly_authentic_yellow",     "topps_clearly_autographed", "topps_clearly_autographed_autograph", "topps_clearly_autographed_black", "topps_clearly_autographed_blue", "topps_clearly_autographed_gold", "topps_clearly_autographed_green",     "topps_clearly_autographed_orange", "topps_clearly_autographed_pink", "topps_clearly_autographed_purple", "topps_clearly_autographed_red", "topps_clearly_autographed_refractor", "topps_clearly_autographed_silver",     "topps_clearly_autographed_xfractor", "topps_clearly_autographed_yellow", "topps_crown_royale", "topps_crown_royale_autograph", "topps_crown_royale_black", "topps_crown_royale_blue",     "topps_crown_royale_gold", "topps_crown_royale_green", "topps_crown_royale_orange", "topps_crown_royale_pink", "topps_crown_royale_purple", "topps_crown_royale_red",     "topps_crown_royale_refractor", "topps_crown_royale_silver", "topps_crown_royale_xfractor", "topps_crown_royale_yellow", "topps_definitive", "topps_definitive_autograph",     "topps_definitive_black", "topps_definitive_blue", "topps_definitive_gold", "topps_definitive_green", "topps_definitive_orange", "topps_definitive_pink",     "topps_definitive_purple", "topps_definitive_red", "topps_definitive_refractor", "topps_definitive_silver", "topps_definitive_xfractor", "topps_definitive_yellow",     "topps_dynasty", "topps_dynasty_autograph", "topps_dynasty_black", "topps_dynasty_blue", "topps_dynasty_gold", "topps_dynasty_green",     "topps_dynasty_orange", "topps_dynasty_pink", "topps_dynasty_purple", "topps_dynasty_red", "topps_dynasty_refractor", "topps_dynasty_silver",     "topps_dynasty_xfractor", "topps_dynasty_yellow", "topps_finest", "topps_finest_autograph", "topps_finest_black", "topps_finest_blue",     "topps_finest_gold", "topps_finest_green", "topps_finest_orange", "topps_finest_pink", "topps_finest_purple", "topps_finest_red",     "topps_finest_refractor", "topps_finest_silver", "topps_finest_xfractor", "topps_finest_yellow", "topps_fire", "topps_fire_autograph",     "topps_fire_black", "topps_fire_blue", "topps_fire_gold", "topps_fire_green", "topps_fire_orange", "topps_fire_pink",     "topps_fire_purple", "topps_fire_red", "topps_fire_refractor", "topps_fire_silver", "topps_fire_xfractor", "topps_fire_yellow",     "topps_five_star", "topps_five_star_autograph", "topps_five_star_black", "topps_five_star_blue", "topps_five_star_gold", "topps_five_star_green",     "topps_five_star_orange", "topps_five_star_pink", "topps_five_star_purple", "topps_five_star_red", "topps_five_star_refractor", "topps_five_star_silver",     "topps_five_star_xfractor", "topps_five_star_yellow", "topps_gold_label", "topps_gold_label_autograph", "topps_gold_label_black", "topps_gold_label_blue",     "topps_gold_label_gold", "topps_gold_label_green", "topps_gold_label_orange", "topps_gold_label_pink", "topps_gold_label_purple", "topps_gold_label_red",     "topps_gold_label_refractor", "topps_gold_label_silver", "topps_gold_label_xfractor", "topps_gold_label_yellow", "topps_heritage", "topps_heritage_autograph",     "topps_heritage_black", "topps_heritage_blue", "topps_heritage_gold", "topps_heritage_green", "topps_heritage_orange", "topps_heritage_pink",     "topps_heritage_purple", "topps_heritage_red", "topps_heritage_refractor", "topps_heritage_silver", "topps_heritage_xfractor", "topps_heritage_yellow",     "topps_inception", "topps_inception_autograph", "topps_inception_black", "topps_inception_blue", "topps_inception_gold", "topps_inception_green",     "topps_inception_orange", "topps_inception_pink", "topps_inception_purple", "topps_inception_red", "topps_inception_refractor", "topps_inception_silver",     "topps_inception_xfractor", "topps_inception_yellow", "topps_legendary", "topps_legendary_autograph", "topps_legendary_black", "topps_legendary_blue",     "topps_legendary_gold", "topps_legendary_green", "topps_legendary_orange", "topps_legendary_pink", "topps_legendary_purple", "topps_legendary_red",     "topps_legendary_refractor", "topps_legendary_silver", "topps_legendary_xfractor", "topps_legendary_yellow", "topps_luminaries", "topps_luminaries_autograph",     "topps_luminaries_black", "topps_luminaries_blue", "topps_luminaries_gold", "topps_luminaries_green", "topps_luminaries_orange", "topps_luminaries_pink",     "topps_luminaries_purple", "topps_luminaries_red", "topps_luminaries_refractor", "topps_luminaries_silver", "topps_luminaries_xfractor", "topps_luminaries_yellow",     "topps_museum_collection", "topps_museum_collection_autograph", "topps_museum_collection_black", "topps_museum_collection_blue", "topps_museum_collection_gold", "topps_museum_collection_green",     "topps_museum_collection_orange", "topps_museum_collection_pink", "topps_museum_collection_purple", "topps_museum_collection_red", "topps_museum_collection_refractor", "topps_museum_collection_silver",     "topps_museum_collection_xfractor", "topps_museum_collection_yellow", "topps_park_collection", "topps_park_collection_autograph", "topps_park_collection_black", "topps_park_collection_blue",     "topps_park_collection_gold", "topps_park_collection_green", "topps_park_collection_orange", "topps_park_collection_pink", "topps_park_collection_purple", "topps_park_collection_red",     "topps_park_collection_refractor", "topps_park_collection_silver", "topps_park_collection_xfractor", "topps_park_collection_yellow", "topps_signed_edition", "topps_signed_edition_autograph",     "topps_signed_edition_black", "topps_signed_edition_blue", "topps_signed_edition_gold", "topps_signed_edition_green", "topps_signed_edition_orange", "topps_signed_edition_pink",     "topps_signed_edition_purple", "topps_signed_edition_red", "topps_signed_edition_refractor", "topps_signed_edition_silver", "topps_signed_edition_xfractor", "topps_signed_edition_yellow",     "topps_supreme", "topps_supreme_autograph", "topps_supreme_black", "topps_supreme_blue", "topps_supreme_gold", "topps_supreme_green",     "topps_supreme_orange", "topps_supreme_pink", "topps_supreme_purple", "topps_supreme_red", "topps_supreme_refractor", "topps_supreme_silver",     "topps_supreme_xfractor", "topps_supreme_yellow", "topps_transcendent", "topps_transcendent_autograph", "topps_transcendent_black", "topps_transcendent_blue",     "topps_transcendent_gold", "topps_transcendent_green", "topps_transcendent_orange", "topps_transcendent_pink", "topps_transcendent_purple", "topps_transcendent_red",     "topps_transcendent_refractor", "topps_transcendent_silver", "topps_transcendent_xfractor", "topps_transcendent_yellow", "topps_tribute", "topps_tribute_autograph",     "topps_tribute_black", "topps_tribute_blue", "topps_tribute_gold", "topps_tribute_green", "topps_tribute_orange", "topps_tribute_pink",     "topps_tribute_purple", "topps_tribute_red", "topps_tribute_refractor", "topps_tribute_silver", "topps_tribute_xfractor", "topps_tribute_yellow",     "topps_triple_threads", "topps_triple_threads_autograph", "topps_triple_threads_black", "topps_triple_threads_blue", "topps_triple_threads_gold", "topps_triple_threads_green",     "topps_triple_threads_orange", "topps_triple_threads_pink", "topps_triple_threads_purple", "topps_triple_threads_red", "topps_triple_threads_refractor", "topps_triple_threads_silver",     "topps_triple_threads_xfractor", "topps_triple_threads_yellow", "tournament_edition", "tournament_edition_chrome", "tournament_edition_foil", "tournament_edition_matte",     "tournament_edition_refractor", "tournament_edition_standard", "tribute_edition", "tribute_gold", "tribute_silver", "triple_autograph",     "ultra_low_serial", "ultra_low_serial_autograph", "ultra_low_serial_black", "ultra_low_serial_gold", "ultra_low_serial_patch", "ultra_low_serial_silver",     "unknown", "unlimited", "unlimited_chrome", "unlimited_foil", "unlimited_matte", "unlimited_refractor",     "unlimited_standard", "upper_deck_artifacts", "upper_deck_artifacts_black", "upper_deck_artifacts_blue", "upper_deck_artifacts_gold", "upper_deck_artifacts_green",     "upper_deck_artifacts_pink", "upper_deck_artifacts_purple", "upper_deck_artifacts_red", "upper_deck_artifacts_silver", "upper_deck_black", "upper_deck_black_black",     "upper_deck_black_blue", "upper_deck_black_box", "upper_deck_black_box_black", "upper_deck_black_box_blue", "upper_deck_black_box_gold", "upper_deck_black_box_green",     "upper_deck_black_box_pink", "upper_deck_black_box_purple", "upper_deck_black_box_red", "upper_deck_black_box_silver", "upper_deck_black_diamond", "upper_deck_black_diamond_black",     "upper_deck_black_diamond_blue", "upper_deck_black_diamond_gold", "upper_deck_black_diamond_green", "upper_deck_black_diamond_pink", "upper_deck_black_diamond_purple", "upper_deck_black_diamond_red",     "upper_deck_black_diamond_silver", "upper_deck_black_gold", "upper_deck_black_green", "upper_deck_black_pink", "upper_deck_black_purple", "upper_deck_black_red",     "upper_deck_black_silver", "upper_deck_certified_autographed", "upper_deck_certified_autographed_black", "upper_deck_certified_autographed_blue", "upper_deck_certified_autographed_gold", "upper_deck_certified_autographed_green",     "upper_deck_certified_autographed_pink", "upper_deck_certified_autographed_purple", "upper_deck_certified_autographed_red", "upper_deck_certified_autographed_silver", "upper_deck_exclusives", "upper_deck_exclusives_black",     "upper_deck_exclusives_blue", "upper_deck_exclusives_gold", "upper_deck_exclusives_green", "upper_deck_exclusives_pink", "upper_deck_exclusives_purple", "upper_deck_exclusives_red",     "upper_deck_exclusives_silver", "upper_deck_exquisite", "upper_deck_exquisite_black", "upper_deck_exquisite_blue", "upper_deck_exquisite_gold", "upper_deck_exquisite_green",     "upper_deck_exquisite_pink", "upper_deck_exquisite_purple", "upper_deck_exquisite_red", "upper_deck_exquisite_silver", "upper_deck_gold_reserve", "upper_deck_gold_reserve_black",     "upper_deck_gold_reserve_blue", "upper_deck_gold_reserve_gold", "upper_deck_gold_reserve_green", "upper_deck_gold_reserve_pink", "upper_deck_gold_reserve_purple", "upper_deck_gold_reserve_red",     "upper_deck_gold_reserve_silver", "upper_deck_nfl_legends", "upper_deck_nfl_legends_black", "upper_deck_nfl_legends_blue", "upper_deck_nfl_legends_gold", "upper_deck_nfl_legends_green",     "upper_deck_nfl_legends_pink", "upper_deck_nfl_legends_purple", "upper_deck_nfl_legends_red", "upper_deck_nfl_legends_silver", "upper_deck_ovation", "upper_deck_ovation_black",     "upper_deck_ovation_blue", "upper_deck_ovation_gold", "upper_deck_ovation_green", "upper_deck_ovation_pink", "upper_deck_ovation_purple", "upper_deck_ovation_red",     "upper_deck_ovation_silver", "upper_deck_premier", "upper_deck_premier_black", "upper_deck_premier_blue", "upper_deck_premier_gold", "upper_deck_premier_green",     "upper_deck_premier_pink", "upper_deck_premier_purple", "upper_deck_premier_red", "upper_deck_premier_silver", "upper_deck_rookie_premiere_edition", "upper_deck_rookie_premiere_edition_black",     "upper_deck_rookie_premiere_edition_blue", "upper_deck_rookie_premiere_edition_gold", "upper_deck_rookie_premiere_edition_green", "upper_deck_rookie_premiere_edition_pink", "upper_deck_rookie_premiere_edition_purple", "upper_deck_rookie_premiere_edition_red",     "upper_deck_rookie_premiere_edition_silver", "upper_deck_sp_authentic", "upper_deck_sp_authentic_black", "upper_deck_sp_authentic_blue", "upper_deck_sp_authentic_gold", "upper_deck_sp_authentic_green",     "upper_deck_sp_authentic_pink", "upper_deck_sp_authentic_purple", "upper_deck_sp_authentic_red", "upper_deck_sp_authentic_silver", "upper_deck_sp_game_used", "upper_deck_sp_game_used_black",     "upper_deck_sp_game_used_blue", "upper_deck_sp_game_used_gold", "upper_deck_sp_game_used_green", "upper_deck_sp_game_used_pink", "upper_deck_sp_game_used_purple", "upper_deck_sp_game_used_red",     "upper_deck_sp_game_used_silver", "upper_deck_sweet_spot", "upper_deck_sweet_spot_black", "upper_deck_sweet_spot_blue", "upper_deck_sweet_spot_gold", "upper_deck_sweet_spot_green",     "upper_deck_sweet_spot_pink", "upper_deck_sweet_spot_purple", "upper_deck_sweet_spot_red", "upper_deck_sweet_spot_silver", "upper_deck_victory", "upper_deck_victory_black",     "upper_deck_victory_blue", "upper_deck_victory_gold", "upper_deck_victory_green", "upper_deck_victory_pink", "upper_deck_victory_purple", "upper_deck_victory_red",     "upper_deck_victory_silver", "veterans", "vintage", "vintage_black_border", "vintage_error", "vintage_excellent",     "vintage_foil", "vintage_gold_border", "vintage_good", "vintage_mint", "vintage_near_mint", "vintage_non_foil",     "vintage_reprint", "vintage_reprint_excellent", "vintage_reprint_good", "vintage_reprint_mint", "vintage_reprint_near_mint", "vintage_reprint_very_good",     "vintage_silver_border", "vintage_very_good", "walmart_exclusive_gold", "walmart_exclusive_silver", "walmart_numbered", "web_exclusive_gold",     "web_exclusive_silver", "white", "white_black", "white_gold", "white_silver")
CHROMELIKE = ('1st_edition_chrome', 'artist_proof_chrome', 'artist_signed_chrome', 'black_chrome', 'blister_exclusive_chrome', 'burst_chrome', 'chrome', 'convention_exclusive_chrome', 'cosmic_chrome', 'diamond_chrome', 'electric_chrome', 'emerald_chrome', 'gold_chrome', 'hobby_exclusive_chrome', 'holographic_chrome', 'online_exclusive_chrome', 'promo_chrome', 'rainbow_foil_chrome', 'redemption_chrome', 'regional_exclusive_chrome', 'retail_exclusive_chrome', 'ruby_chrome', 'sapphire_chrome', 'shadowless_chrome', 'silver_chrome', 'sketch_chrome', 'topps_chrome', 'topps_chrome_autograph', 'topps_chrome_black', 'topps_chrome_blue', 'topps_chrome_gold', 'topps_chrome_green', 'topps_chrome_orange', 'topps_chrome_pink', 'topps_chrome_purple', 'topps_chrome_red', 'topps_chrome_refractor', 'topps_chrome_silver', 'topps_chrome_xfractor', 'topps_chrome_yellow', 'tournament_edition_chrome', 'unlimited_chrome')
CORNERS = ('tl', 'tr', 'br', 'bl')  # top-left, top-right, bottom-right, bottom-left
EDGES = ('top', 'right', 'bottom', 'left')
VISIBLE_LENGTH_MM = 1.0  # Defect visibility threshold: length in mm
VISIBLE_AREA_MM2 = 1.0  # Defect visibility threshold: area in mm2

ELIGIBILITY_TEXT = {
    "ruled_out": "The photos show evidence that a PSA 10 is not supported (see reasons).",
    "unlikely": "Visible evidence points away from a PSA 10; a PSA 9 or lower is the more likely outcome.",
    "uncertain": "No observed blocker, but open questions remain that decide between a PSA 9 and a PSA 10.",
    "credible_candidate": "Everything the photos can check is clean at adequate coverage. This supports considering the card "
                          "for a Gem Mint grade; it is not a prediction that PSA will grade it a 10.",
    "insufficient_evidence": "The photos do not allow a Gem Mint assessment.",
}
IMPACT_RANK = {"none": 0, "open": 1, "possible": 2, "likely_block": 3, "block": 4}

# ---------------------------------------------------------------------------------------------------------
# Characteristic bookkeeping
# ---------------------------------------------------------------------------------------------------------


def _visibility(f: dict) -> str:
    """'visible' (likely seen without magnification) or 'magnification' (needs a loupe). Model heuristic."""
    m = f.get("measurements", {})
    length = m.get("length_mm") or 0
    area = m.get("area_mm2") or m.get("missing_area_mm2") or 0
    if f.get("severity") == "moderate" or length >= VISIBLE_LENGTH_MM or area >= VISIBLE_AREA_MM2:
        return "visible"
    return "magnification"


def _char_for(f: dict) -> str | None:
    """Which characteristic a finding belongs to (None = not a defect claim, e.g. glare)."""
    cat, tgt = f["category"], f.get("target", "")
    if cat == "glare_region":
        return None
    if cat.startswith("corner_"):
        return tgt                                   # corner_tl ...
    if cat.startswith("edge_"):
        return tgt                                   # edge_top ...
    if cat in ("surface_linear_mark", "surface_relief_line"):
        return "linear_marks"
    if cat == "surface_relief_dipole":
        return "dents"
    if cat in ("surface_gloss_variation", "surface_periodic_banding"):
        return "finish"
    if cat in ("surface_stain", "surface_spot"):
        return "stains"
    if cat == "alteration_indicator":
        return "manufacturing"
    if cat == "manual":
        if tgt.startswith(("corner_", "edge_")):
            return tgt
        return "surface_other"
    return "surface_other"


def _roi_state(comp: dict, ids: tuple) -> str:
    states = {r["id"]: r["inspectable"] for r in comp.get("rois", [])}
    vals = [states.get(i, "no") for i in ids]
    return "no" if "no" in vals else "partial" if "partial" in vals else "yes"


def reconcile_duplicate_findings(findings):
    """Collapse only exact repeated observations with identical grading semantics.
    Nearby or conflicting candidates remain separate; no automatic confirmation.
    """
    groups = {}
    representatives = []
    aliases = {}
    for f in findings:
        box = f.get("box")
        if (not isinstance(box, (list, tuple)) or len(box) != 4 or not f.get("id")
                or not all(isinstance(v,(int,float)) and np.isfinite(v) for v in box) or min(box[2:])<=0):
            representatives.append(f)
            continue
        # Exact geometry alone is insufficient: retain different classifications,
        # severities, review states, measurements and visibility.
        key = (f.get("side"), f.get("category"), f.get("target"), tuple(box),
               f.get("classification"), f.get("severity"), finding_state(f),
               _visibility(f), repr(sorted((f.get("measurements") or {}).items())),
               repr(f.get("review")))
        if key in groups:
            aliases.setdefault(groups[key]["id"], []).append(f["id"])
        else:
            groups[key] = f
            representatives.append(f)
    return representatives, aliases


def _finding_status(fs: list) -> tuple[str, str, tuple, list, list]:
    """-> (status, impact, (cons_cap, opt_cap), finding_ids, notes) from this characteristic's findings."""
    status, impact, cap, ids, notes = "clear", "none", (10, 10), [], []

    def bump(st, imp):
        nonlocal status, impact
        if IMPACT_RANK[imp] > IMPACT_RANK[impact]:
            status, impact = st, imp

    fs, aliases = reconcile_duplicate_findings(fs)
    for f in fs:
        st = finding_state(f)
        if st is None or f.get("severity") == "info":
            continue
        c = FINDING_CAPS[st][f["severity"]]
        severities=f.get("severity_interval",[])
        if severities and all(v in FINDING_CAPS[st] for v in severities):
            options=[FINDING_CAPS[st][v] for v in severities+[f["severity"]]]
            c=(min(v[0] for v in options),max(v[1] for v in options))
            notes.append(f"{f['id']}: measurement uncertainty crosses a severity boundary.")
        vis = _visibility(f)
        if c != (10, 10):
            cap = (min(cap[0], c[0]), min(cap[1], c[1]))
            ids.append(f["id"])
            if aliases.get(f["id"]):
                notes.append(f"{f['id']}: repeated equivalent observations: " + ", ".join(aliases[f["id"]]))
        if st == "confirmed":
            if f["severity"] == "moderate" or vis == "visible":
                bump("severe" if f["severity"] == "moderate" else "blocks_10", "block")
                notes.append(f"{f['id']}: confirmed and likely visible without magnification.")
            else:
                bump("blocks_10", "likely_block")
                notes.append(f"{f['id']}: confirmed but small (magnification-only); a PSA 10 would depend on the grader overlooking it.")
        elif st == "candidate":
            if f["severity"] == "moderate":
                bump("blocks_10", "likely_block")
                notes.append(f"{f['id']}: unconfirmed moderate candidate; review its evidence crops.")
            else:
                bump("minor_concern", "possible")
                notes.append(f"{f['id']}: unconfirmed minor candidate ({vis}); review its evidence crops.")
        elif st == "unresolved":
            bump("unresolved", "open")
            notes.append(f"{f['id']}: could not be separated from an image artifact ({f['classification'].replace('_', ' ')}).")
    return status, impact, cap, ids, notes


def _zone(pct: float, unc: float, nominal: float, outer: float | None):
    lo, hi = pct - unc, pct + unc
    if hi <= nominal:
        return "inside_nominal", lo, hi
    if outer is None:
        return ("straddles_nominal" if lo <= nominal else "beyond_nominal"), lo, hi
    if lo > outer:
        return "beyond_outer", lo, hi
    if lo > nominal:
        return ("discretion_band" if hi <= outer else "straddles_outer"), lo, hi
    return "straddles_nominal", lo, hi


# ---------------------------------------------------------------------------------------------------------
# Centering (front 55/45 vs 50/50, and reverse)
# ---------------------------------------------------------------------------------------------------------

def _centering_char(side_name: str, s: dict | None, std: Standards) -> dict:
    cid = f"{side_name}_centering"
    front = side_name == "front"
    nominal = float(std.front_limit(10) if front else std.back_limit(10))
    outer = float(std.front_discretion(10)) if front else None
    basis = "official"
    label = "Front centering" if front else "Reverse centering"
    base = {"id": cid, "label": label, "group": "centering", "side": side_name, "basis": basis,
            "human_required": False, "findings": [], "grade_cap": (10, 10)}
    if not (s and s.get("ok")):
        return {**base, "status": "not_assessable", "impact": "open", "observed": f"{side_name} photo missing or unreadable.",
                "notes": [], "detail": None}
    c = s["centering"]
    if not c.get("measurable") or s["quality"]["sufficient_for"].get("centering") is False:
        return {**base, "status": "not_assessable", "impact": "open",
                "observed": c.get("reason") or "Centering could not be measured reliably.", "notes": [], "detail": None}
    pct, unc = float(c["worst_pct"]), float(c["uncertainty_pct"])
    zone, lo, hi = _zone(pct, unc, nominal, outer)
    detail = {"worst_pct": pct, "uncertainty_pct": unc, "interval": [round(lo, 2), round(hi, 2)], "zone": zone,
              "nominal_limit_pct": nominal, "outer_limit_pct": outer, "worst_axis": c["worst_axis"],
              "lr_split": c["lr_split"], "tb_split": c["tb_split"],
              "margin_to_nominal_points": round(nominal - pct, 2),
              "resolves_50_vs_55": bool(2 * unc < 5.0)}
    notes = []
    if not detail["resolves_50_vs_55"]:
        notes.append(f"Measurement uncertainty ±{unc:.1f} points is too large to separate 50/50 from 55/45.")
    if front:
        if zone == "inside_nominal":
            status, impact = "clear", "none"
            obs = f"{pct:.1f}/{100 - pct:.1f} on {c['worst_axis']} (±{unc:.1f}); inside the 55/45 limit even at the pessimistic end."
        elif zone == "straddles_nominal":
            status, impact = "minor_concern", "possible"
            obs = f"{pct:.1f}/{100 - pct:.1f} (±{unc:.1f}) straddles the nominal 55/45 limit: the photo cannot say which side it falls on."
        elif zone == "discretion_band":
            status, impact = "minor_concern", "possible"
            obs = (f"{pct:.1f}/{100 - pct:.1f} (±{unc:.1f}) exceeds PSA's approximate 55/45 front limit. "
                   "GemGradeIQ uses 55/45 to 60/40 for sensitivity analysis only. A grader considers eye appeal.")
            notes.append("PSA lists approximately 55/45. The 60/40 outer bound is an internal assumption.")
        elif zone == "straddles_outer":
            status, impact = "blocks_10", "likely_block"
            obs = f"{pct:.1f}/{100 - pct:.1f} (±{unc:.1f}) exceeds PSA's approximate 55/45 limit and overlaps the internal 60/40 boundary."
        else:
            status, impact = "blocks_10", "block"
            obs = f"{pct:.1f}/{100 - pct:.1f} (±{unc:.1f}) is worse than 60/40 even at the optimistic end, beyond PSA's approximate 55/45 front limit."
    else:
        if zone == "inside_nominal":
            status, impact = "clear", "none"
            obs = f"{pct:.1f}/{100 - pct:.1f} (±{unc:.1f}); inside the 75/25 reverse limit even at the pessimistic end."
        elif zone == "straddles_nominal":
            status, impact = "minor_concern", "possible"
            obs = f"{pct:.1f}/{100 - pct:.1f} (±{unc:.1f}) straddles the 75/25 reverse limit."
        else:
            status, impact = "blocks_10", "block"
            obs = f"{pct:.1f}/{100 - pct:.1f} (±{unc:.1f}) is worse than 75/25 even at the optimistic end."
    return {**base, "status": status, "impact": impact, "observed": obs, "notes": notes, "detail": detail}


# ---------------------------------------------------------------------------------------------------------
# Main entry
# ---------------------------------------------------------------------------------------------------------

_CHAR_META = {
    "linear_marks": ("Hairline scratches / linear marks", "surface", ("border_surface", "artwork_relief"), False,
                     "PSA's PSA 10 wording requires a virtually perfect card; a scratch and a factory print line are both surface flaws."),
    "dents": ("Dents / indentations", "surface", ("artwork_relief",), False, "Surface relief seen only through lighting differences."),
    "finish": ("Surface finish / gloss irregularities", "surface", ("artwork_relief",), True,
               "PSA 10 requires full original gloss (official). Gloss needs raking-light judgment by a person."),
    "stains": ("Staining / spots", "surface", ("border_surface",), True,
               "PSA 10 must be free of staining of any kind (official). Photos can only check borders automatically."),
    "manufacturing": ("Manufacturing / print defects", "print", (), True,
                      "Ink dots, registration errors and roller marks cannot be separated from artwork content automatically."),
    "surface_other": ("Other surface observations", "surface", (), False, "Reviewer-entered observations."),
}


def analyze_gem(result: dict, std: Standards | None = None, traits: dict | None = None,
                model: dict | None = None, reliability: dict | None = None, *,
                model_provider: Callable[[dict], dict | None] | None = None) -> dict:
    """result: pipeline output with 'front'/'back' side dicts (and optionally 'card_traits')."""
    std = std or load_standards(result.get("standards_version"))
    traits = {**(result.get("card_traits") or {}), **(traits or {})}
    finish = traits.get("finish") if traits.get("finish") in FINISHES else "unknown"
    chrome = finish in CHROMELIKE or any(part in finish.split('_') for part in ('chrome', 'refractor', 'foil', 'holo', 'holographic'))
    sides = {"front": result.get("front"), "back": result.get("back")}
    chars: list[dict] = []

    # --- centering ---
    for name in ("front", "back"):
        chars.append(_centering_char(name, sides[name], std))

    # --- per-side physical characteristics ---
    for name, s in sides.items():
        ok = bool(s and s.get("ok"))
        findings = (s or {}).get("findings", []) if ok else []
        comp = (s or {}).get("completeness", {}) if ok else {}
        by_char: dict[str, list] = {}
        for f in findings:
            if f.get("status") == "rejected":
                continue
            k = _char_for(f)
            if k:
                by_char.setdefault(k, []).append(f)

        def build(cid, label, group, roi_ids, human, basis_text, key, side_ok=ok):
            fs = by_char.get(key, [])
            st, imp, cap, ids, notes = _finding_status(fs)
            roi = _roi_state(comp, roi_ids) if (side_ok and roi_ids) else ("no" if not side_ok else "yes")
            if not side_ok:
                st, imp, notes = "not_assessable", "open", [f"{name} photo missing or unreadable."]
            elif imp == "none":
                if roi == "no":
                    st, imp = "not_assessable", "open"
                    notes = _roi_reasons(comp, roi_ids)
                elif roi == "partial":
                    st, imp = "limited", "open"
                    notes = _roi_reasons(comp, roi_ids)
                elif human:
                    st, imp = "limited", "open"
                    notes = [basis_text]
            elif imp in ("open",) and roi == "no":
                pass
            if ids:
                observed = f"{len(ids)} finding(s): " + ", ".join(ids)
            else:
                observed = {"clear": "No finding at adequate coverage.", "limited": "No finding, but coverage is incomplete.",
                            "not_assessable": "Not assessable from the supplied photos."}.get(st, "See notes.")
            detail = None
            if group in ("corners", "edges") and side_ok:
                key_name = "radius_mm" if group == "corners" else "roughness_rms_mm"
                item = next((i for i in (s.get("wear") or {}).get(group, [])
                             if key == group[:-1] + "_" + i["id"]), None)
                if (item and (item.get("outline_only") or (roi == "yes" and item.get("status") in
                             ("clean_observed", "minor_candidate", "visible_candidate"))
                         or (item.get("measurement_sources") or {}).get(key_name))
                        and isinstance(item.get(key_name), (int, float))
                        and not isinstance(item[key_name], bool) and np.isfinite(item[key_name]) and item[key_name] >= 0):
                    scope = "Measured outline" if roi == "yes" else "Outline only"
                    detail = {key_name: item[key_name], "scope": scope + ", estimated from image scale"}
                    if (item.get("measurement_sources") or {}).get(key_name):
                        detail["measurement_sources"] = item["measurement_sources"][key_name]
                    if not ids and roi != "yes":
                        observed = "Outline measured. Whitening remains uncertain."
            states = {f["id"]: finding_state(f) for f in fs if f["id"] in ids}
            chars.append({"id": cid, "label": label, "group": group, "side": name,
                          "basis": {"corners": "official", "edges": "secondary"}.get(group, "model"),
                          "finding_states": states,
                          "human_required": human, "status": st, "impact": imp, "grade_cap": cap, "findings": ids,
                          "observed": observed, "notes": notes, "detail": detail, "roi_state": roi})

        for c in CORNERS:
            build(f"{name}_corner_{c}", f"{name.capitalize()} {c.upper()} corner", "corners", (f"corner_{c}",), False,
                  "PSA 10 requires four perfectly sharp corners (official).", f"corner_{c}")
        for e in EDGES:
            build(f"{name}_edge_{e}", f"{name.capitalize()} {e} edge", "edges", (f"edge_{e}",), False,
                  "PSA 10 requires full original gloss and no chipping or whitening along edges (secondary reading of PSA).", f"edge_{e}")
        for key, (label, group, rois, human, text) in _CHAR_META.items():
            if key == "surface_other" and not by_char.get(key):
                continue
            build(f"{name}_{key}", f"{name.capitalize()} {label.lower()}", group, rois, human, text, key)
        # print lines: chrome / refractor / foil need a person
        pl_imp = "open"
        chars.append({"id": f"{name}_print_lines", "label": f"{name.capitalize()} print lines (chrome/refractor/foil)",
                      "group": "print", "side": name, "basis": "official", "human_required": True,
                      "status": "not_assessable", "impact": pl_imp, "grade_cap": (10, 10), "findings": [],
                      "observed": ("Print lines are a common factory flaw on chrome/refractor/foil finishes and PSA counts them as surface "
                                   "defects; a flat photo cannot separate them from artwork." if chrome else
                                   "Print lines cannot be separated from artwork content in a flat photo."),
                      "notes": ["Straight parallel lines found by the relief detector appear under 'linear marks' and may be print lines "
                                "or scratches; both count against a 10."], "detail": None, "priority_hint": 1 if chrome else 3})

    # --- eye appeal (informational, human) ---
    flaws = [f for k in ("front", "back") for f in ((sides[k] or {}).get("findings", []) if sides[k] and sides[k].get("ok") else [])
             if finding_state(f) in ("confirmed", "candidate") and f.get("severity") != "info"]
    flaws, eye_aliases = reconcile_duplicate_findings(flaws)
    vis = [f["id"] for f in flaws if _visibility(f) == "visible"]
    mag = [f["id"] for f in flaws if _visibility(f) == "magnification"]
    cen_f = next((c for c in chars if c["id"] == "front_centering"), None)
    chars.append({"id": "eye_appeal", "label": "Eye appeal", "group": "eye_appeal", "side": "both", "basis": "official",
                  "human_required": True, "status": "limited", "impact": "open", "grade_cap": (10, 10), "findings": vis + mag,
                  "observed": (f"{len(vis)} finding(s) likely visible without magnification, {len(mag)} needing a loupe. "
                               "Eye appeal itself is a PSA grader judgment."),
                  "notes": ["Official: graders may make a judgment call based on the strength or weakness of eye appeal.",
                            "Visibility split is a GemGradeIQ heuristic (length >= 3 mm, area >= 2 mm2, or moderate severity)."]
                  + (["Front centering is in PSA's discretion range, so eye appeal decides it."]
                     if cen_f and (cen_f.get("detail") or {}).get("zone") in ("discretion_band", "straddles_nominal") else []),
                  "detail": {"visible_findings": vis, "magnification_only": mag, "equivalent_observations": eye_aliases}})


    # Research diagnostics never feed the grade ceiling or confidence calculation.
    findings = [f for side in sides.values() if side and side.get("ok")
                for f in side.get("findings", []) if f.get("status") != "rejected"]
    result["advanced_ai_fusion"] = _experimental_diagnostics(findings)
    # Model features depend on measured characteristics and finish only.
    # Resolve the public prediction before assembling the single verdict.
    if model_provider is not None:
        model = model_provider({"characteristics": chars, "card_traits": {"finish": finish}})
    return _assemble(result, std, sides, chars, finish, model, reliability)


def _experimental_diagnostics(findings):
    """Track actual outputs, without counting defaults or voting them into a grade."""
    groups = (
        ("next_gen", next_gen_analyzer.next_gen_grade_prediction, "next_gen_grade", "next_gen_confidence",
         ("quantum_neural_fusion", "chaos_theory", "topological_data_analysis", "swarm_intelligence",
          "genetic_algorithm", "fuzzy_logic", "wavelet_analysis")),
        ("quantum_analysis", quantum_analyzer.quantum_grade_prediction, "quantum_grade", "quantum_confidence",
         ("superposition", "entanglement_strength", "interference", "tunneling_prob", "variational_opt",
          "grover_result", "fft_spectrum", "amplitude_state")),
        ("quantum_machine_learning", quantum_ml_engine.quantum_grade_prediction, "quantum_ml_grade",
         "quantum_ml_confidence", ("quantum_neural_network", "quantum_svm", "quantum_pca",
         "quantum_clustering", "quantum_feature_map", "quantum_error_correction", "quantum_circuit_opt",
         "quantum_annealing", "variational_quantum", "ensemble_consensus")),
    )
    minimum = {"chaos_theory": 3, "topological_data_analysis": 3, "wavelet_analysis": 2,
               "entanglement_strength": 2, "fft_spectrum": 2, "quantum_svm": 2, "quantum_pca": 2,
               "quantum_clustering": 2, "quantum_error_correction": 2, "ensemble_consensus": 2}
    methods = {}
    output = {"methodology": "Experimental classical simulations on candidate findings",
              "used_for_grading": False, "calibrated": False, "finding_count": len(findings),
              "methods": methods}
    # Existing detector heuristics are used on copies. Never change the original findings.
    inputs = []
    for finding in findings:
        try:
            inputs.append(dict(finding, ai_confidence=calculate_confidence_score(finding)))
        except (AttributeError, TypeError, ValueError, ArithmeticError):
            # A malformed measurement must not interrupt the supported analysis.
            continue
    output["usable_findings"] = len(inputs)
    scores, strengths = [], []
    for group, run, score, strength, keys in groups:
        try:
            values = run(inputs) if inputs else {}
            error = None
        except Exception as exc:
            # Keep independent experiments and the main inspection available.
            values, error = {}, type(exc).__name__
        for key in keys:
            required = minimum.get(key, 1)
            if len(inputs) < required:
                methods[key] = {"status": "unable_to_assess", "minimum_findings": required}
                values[key] = None
            elif error or not _finite_output(values.get(key)):
                methods[key] = {"status": "failed", "reason": error or "Missing or nonfinite result"}
                values[key] = None
            else:
                methods[key] = {"status": "evaluated"}
        if (all(methods[k]["status"] == "evaluated" for k in keys)
                and _finite_output(values.get(score)) and _finite_output(values.get(strength))):
            scores.append(values[score])
            strengths.append(values[strength])
        else:
            values[score] = values[strength] = None
        output[group] = values
    output["registered_methods"] = len(methods)
    output["evaluated_methods"] = sum(m["status"] == "evaluated" for m in methods.values())
    output["enabled"] = output["evaluated_methods"] > 0
    # Retain the legacy API fields for research clients. These are uncalibrated
    # indices, not a PSA estimate or the report's evidence confidence score.
    output["consensus_grade"] = float(np.mean(scores)) if len(scores) == len(groups) else None
    output["consensus_confidence"] = float(np.mean(strengths)) if len(strengths) == len(groups) else None
    return output


def _finite_output(value):
    if isinstance(value, dict):
        return bool(value) and all(_finite_output(v) for v in value.values())
    if isinstance(value, (tuple, list)):
        return bool(value) and all(_finite_output(v) for v in value)
    if isinstance(value, str):
        return bool(value)
    return isinstance(value, (int, float, np.number, np.bool_)) and bool(np.isfinite(value))


def _roi_reasons(comp: dict, ids: tuple) -> list:
    out = []
    for r in comp.get("rois", []):
        if r["id"] in ids and r["inspectable"] != "yes":
            out += r["reasons"] or [f"{r['label']}: {r['inspectable']}"]
    return out or ["Coverage is incomplete."]


# ---------------------------------------------------------------------------------------------------------
# Verdict, reasons, inspection plan
# ---------------------------------------------------------------------------------------------------------

def physical_flaw_sites(chars, include_candidates, findings):
    """Count distinct canonical regions, not detector categories or photo counts.

    Ambiguous/missing geometry is not evidence of an additional distinct site.
    Overlap grouping is conservative and uncalibrated.
    """
    eligible = {"confirmed", "candidate"} if include_candidates else {"confirmed"}
    ids = {fid for c in chars if c["group"] not in ("centering", "eye_appeal")
           for fid, state in c.get("finding_states", {}).items()
           if state in eligible and fid in c["findings"]}
    sites = []
    unknown = []
    for f in sorted(findings, key=lambda f: str(f.get("id"))):
        if f.get("id") not in ids or finding_state(f) not in eligible:
            continue
        box = f.get("box")
        side = f.get("side")
        if (side not in ("front","back") or not isinstance(box,(list,tuple)) or len(box)!=4
                or not all(isinstance(v,(int,float)) and np.isfinite(v) for v in box)
                or min(box[2:])<=0):
            unknown.append(f.get("id"))
            continue
        x,y,w,h = box
        matches = []
        for site in sites:
            if site["side"] != side:
                continue
            X,Y,W,H = site["anchor"]
            inter = max(0,min(x+w,X+W)-max(x,X))*max(0,min(y+h,Y+H)-max(y,Y))
            if inter / min(w*h,W*H) >= .5:
                matches.append(site)
        if matches:
            # Never bridge two previously distinct anchors into a single site.
            for site in matches:
                site["overlapping_findings"].append(f["id"])
        else:
            sites.append({"side":side,"anchor":list(box),"overlapping_findings":[f["id"]]})
    return {"sites":sites,"unlocalized_findings":unknown,
            "count":len(sites) if sites else int(bool(unknown))}


def reconciled_flaw_bounds(chars, findings, reconciliation):
    """Bound distinct eligible sites without promoting independent optical candidates."""
    possible = physical_flaw_sites(chars, True, findings)
    confirmed = physical_flaw_sites(chars, False, findings)
    def account(include_candidates):
        eligible = {"confirmed", "candidate"} if include_candidates else {"confirmed"}
        ids = {fid for c in chars if c["group"] not in ("centering","eye_appeal")
               for fid,state in c.get("finding_states",{}).items()
               if state in eligible and fid in c["findings"]}
        assignments, uncertain = {}, []
        for f in findings:
            if f.get("id") not in ids or finding_state(f) not in eligible:
                continue
            side = f.get("side")
            record = reconciliation.get(side, {})
            box = f.get("box")
            category = f.get("category")
            shape = "linear" if category in ("surface_linear_mark","surface_relief_line") else category
            matches = []
            if isinstance(box,(list,tuple)) and len(box)==4 and all(isinstance(v,(int,float)) and np.isfinite(v) for v in box) and min(box[2:])>0:
                x,y,w,h=box
                for group in record.get("groups",[]):
                    anchor=group["anchor"]
                    if anchor.get("shape") != shape or anchor.get("side") != side:
                        continue
                    if len({o.get("sha256") for o in group["observations"] if o.get("sha256")}) < 2:
                        continue
                    X,Y,W,H=anchor["box_px"]
                    inter=max(0,min(x+w,X+W)-max(x,X))*max(0,min(y+h,Y+H)-max(y,Y))
                    if inter/(w*h+W*H-inter)>=.5:
                        matches.append(group["id"])
            if len(matches)==1 and not record.get("ambiguous"):
                assignments.setdefault((side,matches[0]),[]).append(f["id"])
            else:
                uncertain.append(f["id"])
        return assignments, uncertain
    for include, report in ((True,possible),(False,confirmed)):
        groups, uncertain = account(include)
        report["provenance_groups"] = [{"side":k[0],"group":k[1],"findings":v} for k,v in groups.items()]
        report["uncertain_findings"] = uncertain
        # Distinct verified associations establish a lower bound. Unassociated
        # findings remain possible separate sites, not additional confirmed sites.
        report["lower_bound"] = max(len(groups), int(bool(groups or uncertain)))
        # Collapse only exact semantic duplicates; overlapping but nonidentical
        # observations remain uncertain, even if their boxes are nearly identical.
        pending = [f for f in findings if f.get("id") in uncertain]
        representatives, aliases = reconcile_duplicate_findings(pending)
        report["unassociated_aliases"] = aliases
        report["upper_bound"] = max(report["lower_bound"], len(groups)+len(representatives))
        # Separate, nonoverlapping canonical regions on the same or opposite
        # sides establish distinct confirmed sites even without a second exposure.
        # Do not use this fallback when registered correspondence is ambiguous.
        if not include and not any(r.get("ambiguous") for r in reconciliation.values()):
            anchors = []
            for f in representatives:
                box = f.get("box")
                if not isinstance(box,(list,tuple)) or len(box)!=4 or not all(
                        isinstance(v,(int,float)) and np.isfinite(v) for v in box) or min(box[2:])<=0:
                    continue
                if f.get("side") not in ("front","back"):
                    continue
                x,y,w,h=box
                if any(f["side"]==side and not (x+w<X or X+W<x or y+h<Y or Y+H<y)
                       for side,(X,Y,W,H) in anchors):
                    continue
                anchors.append((f["side"],box))
            report["lower_bound"] = max(report["lower_bound"],len(anchors))
    possible["count"] = possible["upper_bound"]
    confirmed["count"] = confirmed["lower_bound"]
    return possible, confirmed


def _flaw_sites(chars, include_candidates, findings=None):
    if findings is not None:
        return physical_flaw_sites(chars, include_candidates, findings)["count"]
    # Older records identify a finding by side and ID. The same ID can
    # appear under several characteristics, or be reused on the other side.
    eligible = {"confirmed", "candidate"} if include_candidates else {"confirmed"}
    return len({(c.get("side"), fid)
                for c in chars if c["group"] not in ("centering", "eye_appeal")
                for fid, state in c.get("finding_states", {}).items()
                if fid in c["findings"] and state in eligible})



def numerical_grade_decision(cons, opt, evidence_gaps, gap_chars, unreviewed, model):
    """Separate rule-supported numerical outcomes from unresolved ceilings."""
    sufficient = not (evidence_gaps or gap_chars or unreviewed)
    blockers = {"missing_evidence": list(evidence_gaps),
                "unresolved_characteristics": list(dict.fromkeys(gap_chars)),
                "unreviewed_findings": list(dict.fromkeys(unreviewed))}
    outcome = {"grade": None, "basis": None, "note": "", "decision_blockers": blockers}
    if sufficient and model and model.get("validated") and model.get("prediction"):
        p = model["prediction"]
        outcome.update(grade=10 if p["p_psa10"] >= model["threshold"] and cons >= 10 else min(9, cons),
                       basis="trained_model", note="Validated model subject to the conservative rules ceiling.")
    elif sufficient and cons == opt and cons < 10:
        outcome.update(grade=cons, basis="rules",
                       note="Conservative and optimistic rule ceilings agree; not a calibrated PSA probability.")
    elif not sufficient:
        outcome["note"] = "Not given: unresolved photographic evidence or defect observations remain."
    elif cons != opt:
        outcome["note"] = "Not given: measurement uncertainty allows different grade ceilings."
    else:
        outcome["note"] = "Not given: photos cannot establish PSA 10 and no validated model exists."
        outcome["abstention_reason"] = "validated_model_required"
    return outcome, sufficient


def _assemble(result, std, sides, chars, finish, model, reliability):
    chrome = finish in CHROMELIKE or any(part in finish.split('_') for part in ('chrome', 'refractor', 'foil', 'holo', 'holographic'))
    f, b = sides["front"], sides["back"]
    f_ok, b_ok = bool(f and f.get("ok")), bool(b and b.get("ok"))

    # ----- grade ceilings (dominance: minimum, never an average or a trade-off) -----
    caps_c, caps_o, binding = [10], [10], []
    for c in chars:
        cc, co = c["grade_cap"]
        caps_c.append(cc)
        caps_o.append(co)
    cen = {c["side"]: c for c in chars if c["group"] == "centering"}
    # Either measured face can constrain the ceiling. Missing measurements
    # remain explicit grade blockers below and contribute no invented ratio.
    fd = cen["front"].get("detail") or {}
    bd = cen["back"].get("detail") or {}
    c_cons = None
    if fd or bd:
        c_cons, c_opt = _centering_ceilings(std, fd.get("worst_pct"), bd.get("worst_pct"),
                                          fd.get("uncertainty_pct"), bd.get("uncertainty_pct"))
        caps_c.append(c_cons)
        caps_o.append(c_opt)
    # PSA describes a 9 as tolerating one minor flaw (secondary wording): two or more distinct flaw sites cap at 8 (model).
    physical_findings = [finding for side in sides.values() for finding in (side or {}).get("findings", [])]
    site_evidence = {name: (side or {}).get("physical_reconciliation", {}) for name, side in sides.items()}
    sites_c, sites_o = reconciled_flaw_bounds(chars, physical_findings, site_evidence)
    multi_c = sites_c["count"] >= 2
    multi_o = sites_o["count"] >= 2
    if multi_c:
        caps_c.append(8)
    if multi_o:
        caps_o.append(8)
    cons, opt = min(caps_c), min(caps_o)
    opt = max(opt, cons)
    for c in chars:
        if c["group"] != "centering" and c["grade_cap"][0] == cons and cons < 10:
            binding.append(c["id"])
    if cons < 10 and c_cons == cons:
        binding.append("centering")
    if multi_c and cons == 8:
        binding.append("multiple_flaw_sites")

    # ----- PSA 10 eligibility -----
    blockers = [c for c in chars if c["impact"] == "block"]
    likely = [c for c in chars if c["impact"] == "likely_block"]
    possible = [c for c in chars if c["impact"] == "possible"]
    open_items = [c for c in chars if c["impact"] == "open" and not c["human_required"]]
    human_items = [c for c in chars if c["human_required"]]
    evidence_gaps = []
    for name, side in sides.items():
        for finding in (side or {}).get("findings", []):
            if finding_state(finding) is not None and finding.get("registration_uncertainty_unavailable"):
                evidence_gaps.append(name+": local registration uncertainty unavailable ("+finding["id"]+")")
    for name, side in sides.items():
        for row in (side or {}).get("view_analysis", []):
            validation=row.get("landmark_validation")
            if row.get("role")!="primary" and validation is not None and not validation.get("verified"):
                evidence_gaps.append(name+": unverified supplemental registration ("+row["role"]+")")
    if not f_ok:
        evidence_gaps.append("front photo missing or unreadable")
    elif cen["front"]["status"] == "not_assessable":
        evidence_gaps.append("front centering could not be measured")
    if not b_ok:
        evidence_gaps.append("back photo missing or unreadable")
    elif cen["back"]["status"] == "not_assessable":
        evidence_gaps.append("back centering could not be measured")
    if blockers:
        status = "ruled_out"
    elif likely:
        status = "unlikely"
    elif evidence_gaps:
        status = "insufficient_evidence"
    elif open_items or possible:
        status = "uncertain"
    else:
        status = "credible_candidate"
    if status == "credible_candidate":
        # also require two lighting photos per side so that a clean relief result means something
        for nm, s in (("front", f), ("back", b)):
            if (s["registration"]["lighting_stack"]["images"] < 2) or not s["surface"].get("artwork_relief_assessed"):
                status = "uncertain"

    if status in ("ruled_out", "unlikely"):
        strong = [c for c in chars if IMPACT_RANK[c["impact"]] >= 3 and
                  (c["group"] == "centering" or any(v == "confirmed" for v in c.get("finding_states", {}).values()))]
        basis = "confirmed_or_measured" if strong else "unconfirmed_candidates"
    else:
        basis = None
    reasons9, reasons10 = [], []

    def add9(c, text, strength, source):
        reasons9.append({"characteristic": c["id"], "text": text, "strength": strength, "source": source, "findings": c["findings"]})

    for c in sorted(chars, key=lambda x: -IMPACT_RANK[x["impact"]]):
        if c["impact"] in ("block", "likely_block", "possible"):
            if c["group"] == "centering":
                add9(c, c["observed"], "official_limit" if c["impact"] != "possible" else "near_limit", "official")
            else:
                strength = ("confirmed_defect" if c["impact"] == "block" or any(_is_confirmed(result, fid) for fid in c["findings"])
                            else "unconfirmed_candidate")
                add9(c, f"{c['label']}: " + " ".join(c["notes"][:2]), strength, "model")
    if multi_c:
        reasons9.append({"characteristic": "multiple_flaw_sites", "text": "Two or more separate flaw sites. PSA describes a 9 as allowing one "
                         "minor flaw (secondary wording), so this pattern is capped at 8 by the model.", "strength": "model_rule",
                         "source": "secondary+model", "findings": []})

    for c in chars:
        if c["impact"] == "none" and c["status"] == "clear":
            reasons10.append({"characteristic": c["id"], "text": f"{c['label']}: {c['observed']}", "source": "official" if c["group"] in ("centering", "corners") else "model",
                              "caveat": "A clean result means no flaw was detected at this photo's resolution and coverage, not that none exists.",
                              "findings": []})
        elif c["impact"] == "possible":
            reasons10.append({"characteristic": c["id"], "text": f"{c['label']}: concern is small or unconfirmed, so a PSA 10 remains possible. "
                              + (" ".join(c["notes"][:1])), "source": "model", "caveat": "Depends on review or grader discretion.", "findings": c["findings"]})
    mag_only = [fid for c in chars for fid in c["findings"] if not _is_visible(result, fid)]
    if mag_only and not blockers:
        reasons10.append({"characteristic": "eye_appeal", "text": f"{len(mag_only)} finding(s) are small enough to need magnification; PSA's wording "
                          "allows a slight printing imperfection only if it does not impair overall appeal, and graders weigh eye appeal.",
                          "source": "official+model", "caveat": "Grader judgment; not predictable from photos.", "findings": mag_only})

    # ----- photographic limitations (what could hide a flaw) -----
    limits = _limitations(sides, chars, chrome)
    plan = _inspection_plan(sides, chars, limits, finish, status)

    # ----- evidence sufficiency and most likely grade -----
    gap_chars = [c["id"] for c in chars if c["impact"] == "open" and not c["human_required"]]
    unreviewed = [fid for c in chars for fid in c["findings"] if not _is_confirmed(result, fid)]
    ambiguous_sites = [name for name, record in site_evidence.items() if record.get("ambiguous")]
    if ambiguous_sites:
        evidence_gaps.extend(name + ": ambiguous physical defect correspondence" for name in ambiguous_sites)
    most_likely, sufficient = numerical_grade_decision(cons, opt, evidence_gaps, gap_chars, unreviewed, model)
    most_likely["physical_reconciliation"] = {name: {"groups": len(record.get("groups", [])),
        "ambiguous": len(record.get("ambiguous", [])), "grade_effect": None}
        for name, record in site_evidence.items()}
    most_likely["corroborated_candidates"] = [f["id"] for side in sides.values()
        for f in (side or {}).get("findings", []) if f.get("status") == "candidate"
        and f.get("automatic_resolution", {}).get("state") == "corroborated_candidate"]

    verdict_lines = {"ruled_out": "PSA 10 not supported by the photos.", "unlikely": "More likely a PSA 9 (or lower) than a PSA 10.",
                     "uncertain": "A PSA 10 is still plausible; open items decide it.", "credible_candidate": "Credible PSA 10 candidate on photo evidence.",
                     "insufficient_evidence": "Available photographs do not establish a numerical grade."}
    output = {
        "engine_version": GEM_VERSION,
        "card_traits": {"finish": finish},
        "psa10_eligibility": {"status": status, "label": verdict_lines[status], "summary": ELIGIBILITY_TEXT[status],
                              "evidence_gaps": evidence_gaps, "basis": basis},
        "grade_ceiling": {"conservative": cons, "optimistic": opt, "multi_flaw_rule_applied": multi_c},
        "physical_defect_sites": {"conservative": sites_c, "optimistic": sites_o, "validated": False},
        "most_likely": most_likely,
        "dominance": {"rule": "The grade ceiling is the minimum across all characteristics. Centering has no score that can raise it.",
                      "offsets_applied": False, "binding_characteristics": binding},
        "reasons_psa9": reasons9,
        "reasons_psa10_plausible": reasons10,
        "additional_inspection": plan,
        "photographic_limitations": limits,
        "characteristics": chars,
        "human_required": [{"id": c["id"], "label": c["label"], "why": (c["notes"] or [c["observed"]])[0]} for c in human_items],
        "evidence_sufficient": sufficient,
        "reliability": _reliability_block(reliability, model),
        "standards": {"database_version": std.version, "official_items": std.official_items,
                      "official_page_verified": std.official_page_verified,
                      "official_page_partially_verified": bool(std.data.get("official_page_partially_verified")),
                      "model_assumptions": [
                          "Defect-to-ceiling caps (engine.FINDING_CAPS) and the 'two flaw sites => 8' rule are GemGradeIQ assumptions.",
                          f"A flaw is 'visible without magnification' at >= {VISIBLE_LENGTH_MM} mm length, >= {VISIBLE_AREA_MM2} mm2 area or moderate severity.",
                          "Unconfirmed detector candidates never rule a PSA 10 out; only confirmed defects or measured centering beyond PSA's stated range do.",
                          "PSA 9 reverse centering (90/10) and the 'one minor flaw' wording are secondary-source values."]},
    }
    if "advanced_ai_fusion" in result:
        output["advanced_ai_fusion"] = result["advanced_ai_fusion"]
    return output


def _is_confirmed(result: dict, fid: str) -> bool:
    for k in ("front", "back"):
        s = result.get(k)
        if s and s.get("ok"):
            for f in s["findings"]:
                if f["id"] == fid:
                    return f.get("status") == "confirmed"
    return False


def _is_visible(result: dict, fid: str) -> bool:
    for k in ("front", "back"):
        s = result.get(k)
        if s and s.get("ok"):
            for f in s["findings"]:
                if f["id"] == fid:
                    return _visibility(f) == "visible"
    return False


def _reliability_block(reliability: dict | None, model: dict | None) -> dict:
    r = dict(reliability or {})
    r.setdefault("rules_validated", False)
    r.setdefault("model_validated", bool(model and model.get("validated")))
    r["statement"] = ("These rules are uncalibrated assumptions. No probability is reported unless a trained model has passed GemGradeIQ's "
                      "cross-validated criteria on real PSA outcomes, and even then it is a statistical estimate, not a guarantee.")
    if model:
        r["model"] = {"version": model.get("version"), "threshold": model.get("threshold"), "validated": bool(model.get("validated"))}
    if model and model.get("validated") and model.get("prediction"):
        r["model_prediction"] = model["prediction"]
    return r


def _limitations(sides, chars, chrome) -> list:
    out = []
    for name, s in sides.items():
        if not (s and s.get("ok")):
            out.append({"side": name, "region": "whole side", "why": f"No usable {name} photo.",
                        "could_hide": ["every defect on that side"], "fix": f"Upload a sharp, square-on {name} photo."})
            continue
        floor = s["resolution"]["min_resolvable_feature_mm"]
        out.append({"side": name, "region": "fine detail", "why": f"This photo resolves features of about {floor:.2f} mm or wider; "
                    "hairline scratches and microscopic chipping are narrower than that.",
                    "could_hide": ["hairline scratches (their bright streak may still show under raking light)", "microscopic chipping", "light fraying"],
                    "fix": "Macro photos of corners/edges and two raking-light photos of the surface."})
        for r in s["completeness"]["rois"]:
            if r["id"] == "artwork_print_and_stain":
                continue
            if r["inspectable"] != "yes":
                out.append({"side": name, "region": r["label"], "why": " ".join(r["reasons"]) or "Incomplete coverage.",
                            "could_hide": _could_hide(r["id"], chrome), "fix": " ".join(r["requests"]) or "Retake this region."})
        if s["quality"]["issues"]:
            out.append({"side": name, "region": "image quality", "why": " ".join(s["quality"]["issues"][:3]),
                        "could_hide": ["soft-focus hides print and surface defects"], "fix": " ".join(s["quality"]["requests"][:2])})
        if s["surface"]["glare"]["clipped_fraction"] > 0.01:
            out.append({"side": name, "region": "glare areas", "why": f"{s['surface']['glare']['clipped_fraction'] * 100:.1f}% of the card is blown out.",
                        "could_hide": ["scratches, print lines or dents under the highlight"], "fix": "Retake with diffuse light or a polarizer."})
    return out


def _could_hide(roi_id: str, chrome: bool) -> list:
    if roi_id.startswith("corner"):
        return ["corner whitening", "softness/rounding", "chipping", "fraying"]
    if roi_id.startswith("edge"):
        return ["edge whitening", "nicks and rough cuts", "peeling or delamination"]
    if roi_id == "artwork_relief":
        return ["hairline scratches", "dents and indentations", "creases", "gloss loss", "roller marks"] + (["print lines"] if chrome else [])
    if roi_id == "border_surface":
        return ["border scratches", "spots and stains"]
    if roi_id == "centering":
        return ["centering error larger than the stated uncertainty"]
    return ["unseen flaws"]


def _inspection_plan(sides, chars, limits, finish, status) -> list:
    plan, seen = [], set()
    chrome = finish in CHROMELIKE or any(part in finish.split('_') for part in ('chrome', 'refractor', 'foil', 'holo', 'holographic'))

    def add(pid, prio, kind, what, how, resolves, upload=None):
        if pid in seen:
            return
        seen.add(pid)
        plan.append({"id": pid, "priority": prio, "type": kind, "what": what, "how": how, "resolves": resolves, "upload_to": upload or []})

    for name, s in sides.items():
        if not (s and s.get("ok")):
            add(f"{name}_photo", 1, "photo", f"{name.capitalize()} photo",
                f"Photograph the {name} square-on (camera parallel to the card), card at least 1200 px wide, plain contrasting background, diffuse light.",
                [f"{name}_centering"], [f"{name.capitalize()} \u2192 {shots.HEADERS['overall']}"])
            continue
        c = next(x for x in chars if x["id"] == f"{name}_centering")
        d = c.get("detail") or {}
        if c["status"] == "not_assessable" or (d and (not d["resolves_50_vs_55"] or d["zone"] in ("straddles_nominal", "straddles_outer", "discretion_band"))):
            add(f"{name}_centering", 1, "photo", f"Re-measure {name} centering more precisely",
                "Reshoot square-on with the whole card and its border in frame, card at least 1500 px wide, and keep the card flat. "
                "As a physical check, measure the four border widths with a ruler or loupe; the larger share over the sum of both is the percentage.",
                [f"{name}_centering"], [f"{name.capitalize()} \u2192 {shots.HEADERS['overall']}"])
        relief = [x for x in chars if x["side"] == name and x["id"].endswith(("linear_marks", "dents", "finish"))]
        if any(x["status"] in ("not_assessable", "limited") for x in relief) or s["registration"]["lighting_stack"]["images"] < 2:
            add(f"{name}_raking", 1, "photo", f"Two more {name} photos with a single light from different sides",
                "Keep the camera and card fixed. Using a single light source, take one photo with the lamp low (about 15-30 degrees above the surface) from the left and "
                "another from the right, then upload both as extra lighting angles for the same side. Avoid any blown-out highlights on the card.",
                [f"{name}_linear_marks", f"{name}_dents", f"{name}_finish"], [f"{name.capitalize()} \u2192 {shots.HEADERS['angle']}"])
        have = {m.get("slot") for m in s["registration"].get("macros", []) if m.get("registered") and m.get("slot_valid", True) and m.get("slot")}
        trouble = ("not_assessable", "limited", "unresolved", "minor_concern", "blocks_10", "severe")
        need_c = [k for k in CORNERS if next(x for x in chars if x["id"] == f"{name}_corner_{k}")["status"] in trouble and f"corner_{k}" not in have]
        if need_c:
            add(f"{name}_corner_macros", 2, "photo", "Close-up photos of the " + ", ".join(shots.CORNER_NAMES[k] for k in need_c) + f" {name} corner" + ("s" if len(need_c) > 1 else ""),
                shots.HOWTO["corner"], [f"{name}_corner_{q}" for q in need_c], [shots.upload_path(name, f"corner_{k}") for k in need_c])
        need_e = [k for k in EDGES if next(x for x in chars if x["id"] == f"{name}_edge_{k}")["status"] in trouble and f"edge_{k}" not in have]
        if need_e:
            add(f"{name}_edge_macros", 2, "photo", "Close-up photos of the " + ", ".join(shots.EDGE_NAMES[k] for k in need_e) + f" ({name})",
                shots.HOWTO["edge"], [f"{name}_edge_{q}" for q in need_e], [shots.upload_path(name, f"edge_{k}") for k in need_e])
        if s["surface"]["glare"]["clipped_fraction"] > 0.01:
            add(f"{name}_glare", 2, "photo", f"Retake {name} without glare", "Use diffuse light, move the lamp, or use a polarizer so no area is blown out.",
                [f"{name}_linear_marks", f"{name}_dents"], [f"{name.capitalize()} \u2192 {shots.HEADERS['overall']}"])
    # physical checks: the things photos cannot settle
    add("loupe", 2, "physical", "10x loupe check of all corners and edges, both sides",
        "Under bright diffuse light, look for whitening, softness and nicks. Handle by the edges, clean dry hands, over a soft surface.",
        [x["id"] for x in chars if x["group"] in ("corners", "edges")])
    add("tilt", 1 if chrome else 3, "physical", "Tilt-and-rotate check for print lines and dents",
        "Hold the card under one point light and tilt slowly through several angles while watching the reflection; look for straight parallel lines "
        "(print lines), shadows that appear and vanish (dents) and dull patches (gloss loss)." +
        (" Chrome, refractor and foil finishes need this most." if chrome else ""),
        [f"{n}_print_lines" for n in ("front", "back")] + [f"{n}_finish" for n in ("front", "back")] + [f"{n}_dents" for n in ("front", "back")])
    add("back_stain", 3, "physical", "Inspect the back for stains, wax or gum marks",
        "PSA 10 must be free of staining of any kind (official). Check the back and border under bright light; photos only check borders automatically.",
        ["front_stains", "back_stains"])
    add("arm_length", 3, "physical", "Arm's-length eye-appeal check",
        "View the card at normal handling distance under bright light. Anything that catches the eye without magnification hurts eye appeal.",
        ["eye_appeal"])
    plan.sort(key=lambda p: (p["priority"], p["type"] != "photo"))
    return plan
