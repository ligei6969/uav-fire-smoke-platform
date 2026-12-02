package com.uav.platform.controller;

import com.uav.platform.service.FireIncidentService;
import com.uav.platform.service.IncidentReviewService;
import com.uav.platform.exception.BusinessException;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Controller;
import org.springframework.ui.Model;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;

import java.util.Set;

/** 火情事件列表和详情页面。 */
@Controller
@RequestMapping("/incidents")
public class FireIncidentPageController {

    private final FireIncidentService incidentService;
    private final IncidentReviewService reviewService;

    public FireIncidentPageController(FireIncidentService incidentService, IncidentReviewService reviewService) {
        this.incidentService = incidentService;
        this.reviewService = reviewService;
    }

    @GetMapping
    public String list(@RequestParam(defaultValue = "pending") String view, Model model) {
        if (!Set.of("pending", "all").contains(view)) {
            throw new BusinessException(HttpStatus.BAD_REQUEST, "仅支持待复核或全部事件视图");
        }
        var incidents = incidentService.list();
        var statuses = reviewService.latestStatuses();
        var pending = incidents.stream().filter(item -> !Set.of("CONFIRMED", "FALSE_POSITIVE")
                .contains(statuses.getOrDefault(item.id(), "PENDING_REVIEW"))).toList();
        model.addAttribute("incidents", view.equals("pending") ? pending : incidents);
        model.addAttribute("reviewStatuses", statuses);
        model.addAttribute("pendingCount", pending.size());
        model.addAttribute("totalCount", incidents.size());
        model.addAttribute("view", view);
        return "incidents/list";
    }

    @GetMapping("/{caseId}")
    public String detail(@PathVariable Long caseId, Model model) {
        model.addAttribute("incident", incidentService.get(caseId));
        return "incidents/detail";
    }
}
