package com.uav.platform.exception;

import com.uav.platform.common.Result;
import com.uav.platform.controller.VideoApiController;
import com.uav.platform.controller.VideoAnalysisController;
import com.uav.platform.controller.VideoGeolocationController;
import com.uav.platform.controller.FireIncidentApiController;
import com.uav.platform.controller.IncidentReviewController;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.MethodArgumentNotValidException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.method.annotation.MethodArgumentTypeMismatchException;

/** 把视频 REST API 抛出的异常统一转换成 Result JSON。 */
@RestControllerAdvice(assignableTypes = {
        VideoApiController.class,
        VideoAnalysisController.class,
        VideoGeolocationController.class,
        FireIncidentApiController.class,
        IncidentReviewController.class,
        com.uav.platform.controller.FireAgentController.class
})
public class ApiExceptionHandler {

    @ExceptionHandler(MethodArgumentTypeMismatchException.class)
    public ResponseEntity<Result<Void>> handleParameterType(
            MethodArgumentTypeMismatchException exception) {
        return ResponseEntity.badRequest()
                .body(Result.failure("请求参数格式错误：" + exception.getName()));
    }

    @ExceptionHandler(MethodArgumentNotValidException.class)
    public ResponseEntity<Result<Void>> handleValidation(
            MethodArgumentNotValidException exception) {
        String message = exception.getBindingResult().getFieldErrors().stream()
                .findFirst()
                .map(error -> error.getField() + "：" + error.getDefaultMessage())
                .orElse("请求参数校验失败");
        return ResponseEntity.badRequest().body(Result.failure(message));
    }

    /** 业务异常使用异常中指定的状态码和提示。 */
    @ExceptionHandler(BusinessException.class)
    public ResponseEntity<Result<Void>> handleBusiness(BusinessException exception) {
        return ResponseEntity
                .status(exception.getStatus())
                .body(Result.failure(exception.getMessage()));
    }

    /** 未预料的异常对外只返回通用 500，避免泄露服务器内部信息。 */
    @ExceptionHandler(Exception.class)
    public ResponseEntity<Result<Void>> handleUnexpected(Exception exception) {
        return ResponseEntity
                .status(HttpStatus.INTERNAL_SERVER_ERROR)
                .body(Result.failure("服务器处理请求失败"));
    }
}
