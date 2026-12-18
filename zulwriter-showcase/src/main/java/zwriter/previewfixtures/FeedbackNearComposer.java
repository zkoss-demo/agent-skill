package zwriter.previewfixtures;

import java.math.BigDecimal;

import org.zkoss.zk.ui.Component;
import org.zkoss.zk.ui.select.SelectorComposer;
import org.zkoss.zk.ui.select.annotation.Listen;
import org.zkoss.zk.ui.select.annotation.Wire;
import org.zkoss.zul.Decimalbox;
import org.zkoss.zul.Label;

/**
 * Composer for {@code preview-fixtures/feedback-near.zul}: typing a quantity recalculates the total
 * at the top of the page, and a quantity of zero or less shows the error beside the field.
 */
public class FeedbackNearComposer extends SelectorComposer<Component> {

    private static final long serialVersionUID = 1L;
    private static final BigDecimal UNIT_PRICE = new BigDecimal("12.50");
    private static final int MONEY_SCALE = 2;

    @Wire
    private Decimalbox quantity;

    @Wire
    private Label total;

    @Wire
    private Label quantityError;

    @Listen("onChange = #quantity")
    public void quantityChanged() {
        BigDecimal typed = quantity.getValue();
        total.setValue("Total: " + typed.multiply(UNIT_PRICE).setScale(MONEY_SCALE));
        quantityError.setVisible(typed.signum() <= 0);
    }
}
