# FoodSavo MVP - Quick Start Guide

## 🚀 Launch Instructions

### 1. Start Backend (Terminal 1)
```bash
cd backend
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```
✅ Runs on `http://localhost:8000`

### 2. Start Frontend (Terminal 2)
```bash
cd frontend
npm start
```
✅ Runs on `http://localhost:3000`

### 3. Login with Demo Account
Navigate to: `http://localhost:3000/login`

**Credentials:**
- Email: `demo@foodsavo.com`
- Password: `Demo@123456`

---

## ✨ What's New in This Build

✅ **Branding:** FoodFlow AI → **FoodSavo**
✅ **Units:** All measurements in **lbs** (not kg)
✅ **Dates:** US format **MM/DD/YYYY** (not en-IN)
✅ **Buttons:** Light font-semibold (not bold)
✅ **Navigation:** Removed "Investor View" button
✅ **Sample Data:** "Steak" dishes (not Chicken)
✅ **Design:** Gradient login/signup with centered layout
✅ **Font:** Inter typography globally applied

---

## 📋 Pages Available

After login, access:
- 📊 **Dashboard** - Overview, waste stats, predictions
- 🔮 **Predict** - Get demand predictions
- 📅 **History** - View historical data (in lbs)
- 💬 **Feedback** - Submit feedback

---

## 🔍 Key Changes Summary

| Feature | Before | After |
|---------|--------|-------|
| Brand | FoodFlow AI | FoodSavo |
| Weight Units | kg | lbs |
| Date Format | en-IN | en-US |
| Button Weight | font-bold | font-semibold |
| Investor View | Visible | Removed |
| Login Design | Simple | Gradient + Centered |
| Sample Meal | Chicken | Steak |

---

## 📝 Demo Account Details

```
Email: demo@foodsavo.com
Password: Demo@123456
Status: ✅ Ready to use
```

---

## 🛠 Common Issues

**Backend won't start?**
- Make sure port 8000 is not in use: `netstat -ano | findstr :8000`
- Kill process if needed: `taskkill /PID <PID> /F`

**Frontend build failed?**
- Clear node_modules: `cd frontend && rm -r node_modules && npm install`
- Then run: `npm start`

**Backend connection error in app?**
- Verify backend is running: `http://localhost:8000/health`
- Check browser console for error messages
- Restart backend and refresh frontend

---

**Build Date:** October 23, 2026  
**Status:** ✅ Production Ready
