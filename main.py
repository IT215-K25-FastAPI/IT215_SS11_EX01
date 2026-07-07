from datetime import datetime, timezone
from typing import Any, List, Optional

from fastapi import FastAPI, Depends, HTTPException, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from database import Base, engine, get_db
from models import ParkingSlot
from schemas import ParkingSlotCreate, ParkingSlotResponse

Base.metadata.create_all(bind=engine)

app = FastAPI()


def build_response(
    status_code: int,
    message: str,
    path: str,
    data: Optional[Any] = None,
    error: Optional[str] = None,
) -> dict:
    return {
        "statusCode": status_code,
        "message": message,
        "error": error,
        "data": data,
        "path": path,
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    errors = "; ".join(
        f"{'.'.join(str(loc) for loc in err['loc'] if loc != 'body')}: {err['msg']}"
        for err in exc.errors()
    )
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content=build_response(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            message="Dữ liệu đầu vào không hợp lệ",
            error=errors,
            path=str(request.url.path),
        ),
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content=build_response(
            status_code=exc.status_code,
            message=str(exc.detail),
            error=exc.detail if exc.status_code >= 400 else None,
            path=str(request.url.path),
        ),
    )


@app.post("/parking-slots", status_code=status.HTTP_201_CREATED)
def create_parking_slot(
    payload: ParkingSlotCreate, request: Request, db: Session = Depends(get_db)
):
    new_slot = ParkingSlot(
        slot_code=payload.slot_code,
        zone_name=payload.zone_name,
        max_weight=payload.max_weight,
        is_available=payload.is_available,
    )
    try:
        db.add(new_slot)
        db.commit()
        db.refresh(new_slot)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"slot_code '{payload.slot_code}' đã tồn tại",
        )
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Đã xảy ra lỗi cơ sở dữ liệu, vui lòng thử lại sau",
        )

    data = jsonable_encoder(ParkingSlotResponse.model_validate(new_slot))
    return build_response(
        status_code=status.HTTP_201_CREATED,
        message="Thêm vị trí đỗ xe thành công",
        data=data,
        path=str(request.url.path),
    )


@app.get("/parking-slots")
def get_parking_slots(request: Request, db: Session = Depends(get_db)):
    try:
        slots: List[ParkingSlot] = db.query(ParkingSlot).all()
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Đã xảy ra lỗi cơ sở dữ liệu, vui lòng thử lại sau",
        )

    data = jsonable_encoder(
        [ParkingSlotResponse.model_validate(slot) for slot in slots]
    )
    return build_response(
        status_code=status.HTTP_200_OK,
        message="Lấy danh sách vị trí đỗ xe thành công",
        data=data,
        path=str(request.url.path),
    )


@app.get("/parking-slots/{slot_id}")
def get_parking_slot_detail(
    slot_id: int, request: Request, db: Session = Depends(get_db)
):
    try:
        slot = db.query(ParkingSlot).filter(ParkingSlot.id == slot_id).first()
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Đã xảy ra lỗi cơ sở dữ liệu, vui lòng thử lại sau",
        )

    if not slot:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Parking slot not found",
        )

    data = jsonable_encoder(ParkingSlotResponse.model_validate(slot))
    return build_response(
        status_code=status.HTTP_200_OK,
        message="Lấy chi tiết vị trí đỗ xe thành công",
        data=data,
        path=str(request.url.path),
    )
