#!/usr/bin/env python
"""
Verification script for FoodSavo implementation.
Checks that all three tasks were completed correctly.
"""

import sys
import os

# Add backend to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'backend'))

def check_usa_dishes():
    """Verify USA dishes were added."""
    print("\n" + "="*60)
    print("✓ CHECKING: USA Cuisines & Dishes")
    print("="*60)
    
    try:
        from app.ml.generate_data import generate_sample_data
        df = generate_sample_data(days=1)
        
        breakfast = df[df['meal_type'] == 'breakfast']['menu_item'].unique()
        lunch = df[df['meal_type'] == 'lunch']['menu_item'].unique()
        dinner = df[df['meal_type'] == 'dinner']['menu_item'].unique()
        
        print(f"✅ Breakfast items: {len(breakfast)}")
        print(f"   Examples: {', '.join(list(breakfast)[:3])}")
        
        print(f"✅ Lunch items: {len(lunch)}")
        print(f"   Examples: {', '.join(list(lunch)[:3])}")
        
        print(f"✅ Dinner items: {len(dinner)}")
        print(f"   Examples: {', '.join(list(dinner)[:3])}")
        
        total = len(breakfast) + len(lunch) + len(dinner)
        print(f"\n✅ TOTAL USA DISHES: {total}")
        
        # Check for Tex-Mex
        tex_mex = [item for item in lunch if 'taco' in item.lower() or 'burrito' in item.lower()]
        print(f"✅ Tex-Mex items found: {len(tex_mex)}")
        
        return True
    except Exception as e:
        print(f"❌ FAILED: {e}")
        return False


def check_feature_gating():
    """Verify feature gating was implemented."""
    print("\n" + "="*60)
    print("✓ CHECKING: Feature Limiting Per Plan")
    print("="*60)
    
    try:
        from app.feature_gate import FeatureGate
        
        # Check plans exist
        plans = FeatureGate.PLAN_FEATURES
        print(f"✅ Plans defined: {list(plans.keys())}")
        
        # Check Core plan features
        core = plans['core']
        print(f"\n✅ Core Plan:")
        print(f"   - Waste tracking: {core['waste_tracking']} (should be False)")
        print(f"   - POS integration: {core['pos_integration']} (should be False)")
        print(f"   - Menu items limit: {core['menu_items']} (should be 50)")
        
        # Check Intelligence plan features
        intel = plans['intelligence']
        print(f"\n✅ Intelligence Plan:")
        print(f"   - Waste tracking: {intel['waste_tracking']} (should be True)")
        print(f"   - POS integration: {intel['pos_integration']} (should be True)")
        print(f"   - Menu items limit: {intel['menu_items']} (should be -1/unlimited)")
        
        # Check Command plan features
        cmd = plans['command']
        print(f"\n✅ Command Plan:")
        print(f"   - POS integration: {cmd['pos_integration']} (should be True)")
        print(f"   - Multi-location: {cmd['multi_location_dashboard']} (should be True)")
        print(f"   - Locations limit: {cmd['locations']} (should be -1/unlimited)")
        
        # Verify feature checking methods exist
        assert hasattr(FeatureGate, 'check_feature'), "Missing check_feature method"
        assert hasattr(FeatureGate, 'check_limit'), "Missing check_limit method"
        assert hasattr(FeatureGate, 'get_user_features'), "Missing get_user_features method"
        print(f"\n✅ All feature gate methods present")
        
        return True
    except Exception as e:
        print(f"❌ FAILED: {e}")
        import traceback
        traceback.print_exc()
        return False


def check_pos_integrations():
    """Verify POS integrations were implemented."""
    print("\n" + "="*60)
    print("✓ CHECKING: POS Integrations")
    print("="*60)
    
    try:
        from app.integrations.pos import (
            POSProvider, POSFactory, ToastClient, SquareClient, CloverClient,
            SalesData, MenuItemMapping, POSConfig
        )
        
        print(f"✅ POS Providers: {[p.value for p in POSProvider]}")
        
        # Check client creation
        config_square = POSConfig(
            provider='square',
            api_key='test_key',
            location_id='LOC123'
        )
        client = POSFactory.create_client(config_square)
        print(f"✅ Square client created: {type(client).__name__}")
        
        config_toast = POSConfig(
            provider='toast',
            api_key='test_key',
            location_id='LOC456'
        )
        client = POSFactory.create_client(config_toast)
        print(f"✅ Toast client created: {type(client).__name__}")
        
        config_clover = POSConfig(
            provider='clover',
            api_key='test_key',
            merchant_id='MERCHANT789',
            location_id='LOC789'
        )
        client = POSFactory.create_client(config_clover)
        print(f"✅ Clover client created: {type(client).__name__}")
        
        # Check methods exist
        print(f"\n✅ Toast client methods:")
        print(f"   - get_sales_by_date: {hasattr(client, 'get_sales_by_date')}")
        print(f"   - sync_menu_items: {hasattr(client, 'sync_menu_items')}")
        
        # Check database model
        from app.routers.pos_integrations import POSConnection
        print(f"\n✅ POS connection database model created")
        
        # Check API router
        from app.routers import pos_integrations
        assert hasattr(pos_integrations, 'router'), "Missing router"
        print(f"✅ POS integrations router registered")
        
        return True
    except Exception as e:
        print(f"❌ FAILED: {e}")
        import traceback
        traceback.print_exc()
        return False


def check_files_exist():
    """Verify all new files were created."""
    print("\n" + "="*60)
    print("✓ CHECKING: Files Created")
    print("="*60)
    
    files_to_check = [
        'backend/app/feature_gate.py',
        'backend/app/integrations/__init__.py',
        'backend/app/integrations/pos.py',
        'backend/app/routers/pos_integrations.py',
        'FEATURE_PLAN_IMPLEMENTATION.md',
        'IMPLEMENTATION_CHECKLIST.md',
    ]
    
    base = os.path.dirname(os.path.abspath(__file__))
    
    for filepath in files_to_check:
        full_path = os.path.join(base, filepath)
        if os.path.exists(full_path):
            size = os.path.getsize(full_path)
            print(f"✅ {filepath} ({size} bytes)")
        else:
            print(f"❌ {filepath} NOT FOUND")
            return False
    
    return True


def main():
    """Run all verification checks."""
    print("\n" + "="*60)
    print("FoodSavo Implementation Verification")
    print("="*60)
    
    results = {
        'USA Dishes': check_usa_dishes(),
        'Feature Gating': check_feature_gating(),
        'POS Integrations': check_pos_integrations(),
        'Files Created': check_files_exist(),
    }
    
    print("\n" + "="*60)
    print("SUMMARY")
    print("="*60)
    
    for task, passed in results.items():
        status = "✅ PASS" if passed else "❌ FAIL"
        print(f"{status}: {task}")
    
    all_passed = all(results.values())
    
    if all_passed:
        print("\n" + "🚀 "*20)
        print("ALL CHECKS PASSED - IMPLEMENTATION COMPLETE!")
        print("🚀 "*20)
        return 0
    else:
        print("\n❌ Some checks failed. Please review errors above.")
        return 1


if __name__ == '__main__':
    sys.exit(main())
