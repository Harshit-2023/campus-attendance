from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from datetime import datetime
import gspread
from oauth2client.service_account import ServiceAccountCredentials

app = FastAPI(title="Secure Device Bound Attendance")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

def get_google_sheets():
    scope = ["https://spreadsheets.google.com/feeds", "https://www.googleapis.com/auth/drive"]
    creds = ServiceAccountCredentials.from_json_keyfile_name("credentials.json", scope)
    client = gspread.authorize(creds)
    return client.open("Campus Attendance")

class SecureAttendanceRecord(BaseModel):
    employee_id: str
    employee_name: str
    device_token: str
    latitude: float
    longitude: float
    device_timestamp: str

@app.post("/api/attendance")
async def log_attendance(record: SecureAttendanceRecord):
    try:
        workbook = get_google_sheets()
        attendance_sheet = workbook.sheet1
        registry_sheet = workbook.worksheet("Device_Registry")
        
        # Step 1: Look for the employee in the Device Registry
        registry_records = registry_sheet.get_all_records()
        registered_token = None
        
        for row in registry_records:
            if str(row["Employee ID"]) == str(record.employee_id):
                registered_token = row["Device Token"]
                break
        
        # Step 2: If the employee is NOT registered yet, register this phone as theirs!
        if registered_token is None:
            registry_sheet.append_row([record.employee_id, record.device_token])
            print(f"📱 Registered phone device for new employee: {record.employee_id}")
        
        # Step 3: If they ARE registered, make sure they are using the SAME phone
        elif registered_token != record.device_token:
            print(f"❌ FRAUD WARNING: {record.employee_id} tried to check in from an unauthorized phone!")
            raise HTTPException(status_code=403, detail="Security Error: You can only check-in from your registered personal mobile device.")

        # Step 4: If security checks pass, write to the main attendance sheet
        parsed_time = datetime.fromisoformat(record.device_timestamp.replace("Z", "+00:00"))
        date_str = parsed_time.strftime("%Y-%m-%d")
        time_str = parsed_time.strftime("%I:%M:%S %p")
        
        attendance_sheet.append_row([
            record.employee_id,
            record.employee_name,
            date_str,
            time_str,
            record.latitude,
            record.longitude
        ])
        
        return {"status": "success", "message": f"Verified! Attendance marked for {record.employee_name}."}
        
    except HTTPException as he:
        raise he
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"System Error: {str(e)}")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)